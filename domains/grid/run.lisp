(in-package :weaver)
(defun reference-trace (w initial steps)
  (let ((frames (make-array (1+ steps))))
    (setf (aref frames 0) initial)
    (dotimes (i steps frames)
      (setf (aref frames (1+ i)) (advance w (aref frames i))))))

(defun run-grid (rev doc name target recipe &optional (start 0) parent (workers 4))
  (ensure-that (any-of target "reference" "scalar" "threaded" "metal") "UNAVAILABLE_TARGET" "~a" target)
  (ensure-that (not (field (field *refs* "runs") (name-ok name))) "NAME_EXISTS" "~a" name)
  (let* ((w (load-revision rev)) (req (check-request w doc))
         (steps (request-steps req)) (input (request-initial req))
         (initial (digest "blobs" input)) (dynamics (closure-key w "step"))
         (trajectory (digest "trajectory/1" (vector dynamics initial #() steps)))
         (reference (reference-trace w input steps)) (results (obj)))
    (multiple-value-bind (trace build micros timings)
        (if (equal target "reference") reference
            (worker-trace w recipe input start steps target workers))
      (when build (compare-trace w reference trace start build))
      (let* ((retained (map 'vector (lambda (tick) (aref trace tick)) (request-ticks req)))
             (frames (map 'vector (lambda (tick b) (obj "tick" (+ start tick) "blob" (store "blobs" b)))
                          (request-ticks req) retained))
             (record (obj "trajectory" trajectory "dynamics" dynamics "revision" rev "attempt" (unique-id)
                          "request" doc "input" initial "initial_tick" start
                          "target" (concatenate 'string target "/1") "schedule" "sync/1"
                          "runtime" (lisp-implementation-version) "frames" frames
                          "output" (digest "blobs" (aref trace steps)) "observations" results
                          "steps" steps "termination" "complete")))
        (loop for q across (request-queries req) do (setf (gethash q results) (series w retained q)))
        (when parent (setf (gethash "parent_run" record) parent))
        (when build
          (when (equal target "threaded") (setf (gethash "workers" record) workers))
          (setf (gethash "worker_ns" record) timings (gethash "build" record) build (gethash "worker_micros" record) micros
                (gethash "reference_frames_checked" record) (length trace)))
        (let ((id (store "runs" record)))
          (bind-name "runs" name id)
          (obj "run" id "manifest" record))))))

(defun run-reference (rev doc name) (run-grid rev doc name "reference" "direct"))

(defun frame-request (w b steps)
  (obj "schema" 1 "steps" steps "retain_ticks" (tick-range 0 steps)
       "observe" #("colonies" "population")
       "input" (obj "encoding" "live-xy/1" "cells"
                    (coerce (loop for v across b for i from 0 when (= v 1) collect (coordinate w i)) 'vector))))

(defun resume-grid (name tick steps target recipe out revision &optional (workers 4))
  (let* ((id (lookup "runs" name)) (run (fetch "runs" id))
         (rev (if revision (resolve revision) (field run "revision")))
         (w (load-revision rev))
         (ref (find tick (field run "frames") :key (lambda (r) (field r "tick")))))
    (ensure-that (and (<= (+ tick steps) 128) (equal "sync/1" (field run "schedule"))
                      (equal (closure-key w "step") (field run "dynamics")))
                 "INCOMPATIBLE_SNAPSHOT" "Horizon, schedule or dynamics mismatch")
    (ensure-that ref "MISSING_FRAME" "Tick ~d not retained" tick)
    (let ((b (fetch "blobs" (field ref "blob") tick)))
      (ensure-that (and (= (length b) (length (grid w))) (every (lambda (x) (< x 2)) b))
                   "CORRUPT_BLOB" "Invalid snapshot")
      (run-grid rev (frame-request w b steps) out target recipe tick id workers))))
