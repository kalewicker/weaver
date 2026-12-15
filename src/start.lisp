(require :asdf)
(require :sb-posix)
(defparameter *root* (truename (merge-pathnames "../" (uiop:pathname-directory-pathname *load-truename*))))
(defun source (file) (load (merge-pathnames file *root*)))
(mapc #'source '("src/core.lisp" "domains/grid/schema.lisp" "domains/grid/observe.lisp"
                 "src/store.lisp" "src/change.lisp" "src/reports.lisp" "src/query.lisp" "src/language.lisp" "src/witness.lisp" "src/intent.lisp" "src/workbench.lisp" "src/portable.lisp" "src/cli.lisp"))
(setf weaver::*root-dir* *root*)
(let ((args (cdr sb-ext:*posix-argv*)))
  (handler-case
      (progn
        (when (and (or (weaver::any-of (first args) "run" "verify" "build" "resume") (equal (third args) "--with-run")) (not (uiop:getenv "WEAVER_OFFLINE")))
          (mapc #'source '("domains/grid/step.lisp" "targets/cpp/emit.lisp" "targets/cpp/host.lisp"
                           "domains/grid/run.lisp" "evaluator/e00.lisp" "evaluator/e02.lisp" "evaluator/scalar.lisp")))
        (when (and (not (uiop:getenv "WEAVER_OFFLINE"))
                   (or (and (equal (first args) "propose") (member "--text" args :test #'equal))
                       (equal (third args) "--with-witness")))
          (source "domains/grid/step.lisp"))
        (weaver::main args))
    (error (e)
      (write-line (weaver::json
                   (if (typep e 'weaver::diagnostic)
                       (weaver::obj "error" (weaver::code e) "detail" (weaver::detail e))
                       (weaver::obj "error" "IO_ERROR" "detail" (princ-to-string e)))))
      (sb-ext:exit :code 1))))
