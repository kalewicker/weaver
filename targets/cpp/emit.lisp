(in-package :weaver)
(defvar *root-dir* (asdf:system-source-directory "weaver"))
(defparameter *flags* '("-std=c++20" "-O2" "-Wall" "-Wextra" #-darwin "-lcrypto"))
(defstruct stencil
  (width 3 :type (integer 3 1024)) (height 3 :type (integer 3 1024))
  (x "open" :type string) (y "open" :type string)
  (table nil :type list) (dynamics "" :type string) (stages #() :type vector))

(defun lower-step (w)
  (let* ((edge (edge-for w "step")) (rule (node w "life"))
         (width (world-width w)) (height (world-height w))
         (table (loop for k in '("born" "survive") append
                  (loop for n below 9 collect (if (find n (field rule k)) 1 0)))))
    ;; Fixed synchronous schedule. Only the generated cell loop writes next.
    (make-stencil :width width :height height :x (field edge "x") :y (field edge "y")
                  :table table :dynamics (closure-key w "step")
                  :stages
                  (map 'vector
                       (lambda (s)
                         (destructuring-bind (op read write &rest ids) s
                           (obj "op" op "read" read "write" write "nodes" (coerce ids 'vector)
                                "shape" (vector width height))))
                       '(("load-frame" "input" "old" "board")
                         ("snapshot" "old" "file" "board")
                         ("stencil-count" "old" "count" "step" "motion-edge")
                         ("select-by-center" "old,count" "next" "life" "step")
                         ("swap" "next" "old" "step"))))))

(defun check-stencil (plan)
  ;; The emitter accepts exactly this schedule. In particular the
  ;; stencil and center read old, with one disjoint next write before swap.
  (let ((stages (stencil-stages plan)))
    (ensure-that
     (and (= 18 (length (stencil-table plan))) (every (lambda (x) (typep x 'bit)) (stencil-table plan))
          (axis-p (stencil-x plan)) (axis-p (stencil-y plan))
          (= (length stages) 5)
          (loop for stage across stages
                for (op read write) in '(("load-frame" "input" "old") ("snapshot" "old" "file")
                                         ("stencil-count" "old" "count")
                                         ("select-by-center" "old,count" "next") ("swap" "next" "old"))
                always (and (equal op (field stage "op")) (equal read (field stage "read"))
                            (equal write (field stage "write"))
                            (equalp (field stage "shape") (vector (stencil-width plan) (stencil-height plan)))
                            (plusp (length (field stage "nodes"))))))
     "INVALID_PLAN" "Expected synchronous disjoint-buffer schedule"))
  plan)

(defun emit-axis (out name size mode recipe)
  (let ((wrap (equal mode "wrap")))
    (if (equal recipe "direct")
        (format out "static int ~a(int i) { return ~a; }~%" name
                (if wrap (format nil "(i + ~d) % ~d" size size)
                    (format nil "i >= 0 && i < ~d ? i : -1" size)))
        (format out "static int ~a(int i) { static constexpr int axis[] = {~{~d~^,~}}; return axis[i+1]; }~%"
                name (loop for i from -1 to size collect
                       (cond (wrap (mod i size)) ((< -1 i size) i) (t -1)))))))

(defun target-source (file)
  (uiop:read-file-string (merge-pathnames file *root-dir*)))

(defun metal-axis (out name size mode recipe)
  (if (equal recipe "direct")
      (emit-axis out name size mode recipe)
      (progn
        (format out "constant int ~a_map[] = {~{~d~^,~}};~%" name
                (loop for i from -1 to size collect
                  (cond ((equal mode "wrap") (mod i size)) ((< -1 i size) i) (t -1))))
        (format out "int ~a(int i) { return ~a_map[i+1]; }~%" name name))))

(defun backend-template (target plan recipe)
  (let* ((base (target-source "targets/cpp/worker.cpp"))
         (marker "// INSERT BACKEND") (pos (search marker base)))
    (with-output-to-string (out)
      (format out "constexpr char target[]=~s;~%" target)
      (when (equal target "threaded") (format out "#define THREADED~%"))
      (write-string base out :end pos)
      (cond ((equal target "threaded") (write-string (target-source "targets/cpp/team.hpp") out))
            ((equal target "metal")
             (format out "static const char* shader = R\"MSL(~%#include <metal_stdlib>~%using namespace metal;~%")
             (format out "constant int W=~d, H=~d;~%constant uchar rules[]={~{~d~^,~}};~%"
                     (stencil-width plan) (stencil-height plan) (stencil-table plan))
             (metal-axis out "col" (stencil-width plan) (stencil-x plan) recipe)
             (metal-axis out "row" (stencil-height plan) (stencil-y plan) recipe)
             (write-string (target-source "targets/metal/kernel.metal") out)
             (format out ")MSL\";~%")
             (write-string (target-source "targets/metal/engine.mm") out)))
      (write-string base out :start (+ pos (length marker))))))

(defun emit-source (plan recipe key template target)
  (let ((w (stencil-width plan)) (h (stencil-height plan)))
    (with-output-to-string (out)
      (format out "// board~%constexpr int width=~d, height=~d;~%" w h)
      (format out "// step~%constexpr char build[]=~s, dynamics[]=~s, recipe[]=~s;~%"
              key (stencil-dynamics plan) recipe)
      (when (equal target "metal") (format out "#define GPU_WORKER~%"))
      (format out "#ifndef GPU_WORKER~%// life~%constexpr unsigned char rule[]={~{~d~^,~}};~%" (stencil-table plan))
      (format out "// motion-edge~%")
      (emit-axis out "col" w (stencil-x plan) recipe)
      (emit-axis out "row" h (stencil-y plan) recipe)
      (format out "#endif~%// step, board: synchronous loop and worker transport~%")
      (write-string template out))))

(defun command-status (args dir input output seconds)
  (let* ((log (concatenate 'string dir "stderr"))
         (proc (sb-ext:run-program (first args) (rest args) :search t :wait nil :directory dir
                                   :input input :output output :if-output-exists :supersede
                                   :error log :if-error-exists :supersede)))
    (unwind-protect
         (handler-case
             (progn (sb-ext:with-timeout seconds (sb-ext:process-wait proc))
                    (if (eq :exited (sb-ext:process-status proc)) (sb-ext:process-exit-code proc) 5))
           (sb-ext:timeout ()
             (sb-ext:process-kill proc 9) (sb-ext:process-wait proc) 4))
      (sb-ext:process-close proc))))

(defun worker-build (world recipe target)
  (ensure-that (any-of target "scalar" "threaded" "metal") "UNAVAILABLE_TARGET" "~a" target)
  #-darwin (when (equal target "metal") (fail "UNAVAILABLE_TARGET" "Metal requires macOS"))
  (ensure-that (any-of recipe "direct" "tables") "INVALID_SPEC" "Unknown recipe")
  (let* ((w (check-graph (world-document world))) (plan (check-stencil (lower-step w)))
         (template (backend-template target plan recipe))
         (flags (append *flags* (cond ((equal target "metal")
                                      '("-x" "objective-c++" "-fobjc-arc" "-framework" "Metal" "-framework" "Foundation"))
                                     ((equal target "threaded") '("-pthread")))))
         (compiler (handler-case (uiop:run-program '("c++" "--version") :output :string)
                     (error () (fail "UNAVAILABLE_TARGET" "Need c++ on PATH"))))
         (spec (obj "target" target "compiler" compiler "flags" (coerce flags 'vector) "abi" 1
                    "platform" (vector (software-type) (machine-type) (software-version))
                    "dynamics" (stencil-dynamics plan) "recipe" recipe "stages" (stencil-stages plan)
                    "emission" (sha (utf8 (emit-source plan recipe "" template target)))))
         (key (digest (concatenate 'string target "/1") spec))
         (source (utf8 (emit-source plan recipe key template target)))
         (dir (path (format nil "cache/~a/" key)))
         (cpp (concatenate 'string dir "worker.cpp"))
         (exe (concatenate 'string dir "worker"))
         (meta (concatenate 'string dir "build.json")))
    (ensure-directories-exist dir)
    (when (and (probe-file meta) (probe-file exe) (probe-file cpp))
      (let ((old (ignore-errors (read-json meta))))
        (when (and (hash-table-p old) (equal key (field old "key"))
                   (equal (json spec) (json (field old "spec")))
                   (equal (sha source) (field old "source")) (equalp source (read-bytes cpp))
                   (equal (sha (read-bytes exe)) (field old "artifact")))
          (return-from worker-build (values old exe)))))
    (atomic-write cpp source)
    (incf *backend-builds*)
    (let ((status (command-status (append '("c++") (remove "-lcrypto" flags :test #'equal)
                                          '("worker.cpp" "-o" "candidate") #-darwin '("-lcrypto"))
                                  dir nil nil 30)))
      (ensure-that (zerop status) "BUILD_FAILED" "Compiler exit ~d, see ~astderr" status dir))
    (sb-posix:rename (concatenate 'string dir "candidate") exe)
    (let ((record (obj "key" key "spec" spec "source" (sha source) "artifact" (sha (read-bytes exe)))))
      (atomic-write meta (utf8 (json record)))
      (values record exe))))
