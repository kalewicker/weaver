(in-package :weaver)
(defun run-reference (rev doc name)
  (let* ((w (load-revision rev)) (req (check-request w doc))
         (b (request-initial req)) (initial (digest "blobs" b))
         (frames nil) (results (obj)))
    (loop for q across (request-queries req) do
      (setf (gethash q results) (make-array (length (request-ticks req)))))
    (loop for tick from 0 to (request-steps req)
          for k = (position tick (request-ticks req)) do
      (when k
        (push (obj "tick" tick "blob" (store "blobs" b)) frames)
        (loop for q across (request-queries req) do
          (setf (aref (field results q) k) (observe w b q))))
      (when (< tick (request-steps req)) (setf b (advance w b))))
    (let* ((record (obj "revision" rev "attempt" (unique-id) "request" doc "input" initial
                        "target" "reference/1" "schedule" "sync/1" "runtime" (lisp-implementation-version)
                        "frames" (coerce (nreverse frames) 'vector) "output" (digest "blobs" b)
                        "observations" results "steps" (request-steps req) "termination" "complete"))
           (id (store "runs" record)))
      (bind-name "runs" name id)
      (obj "run" id "manifest" record))))
