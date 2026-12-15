(in-package :weaver)
(defvar *root-dir*)

;; The classifier selects a capability. Only the host can construct operations.
(defparameter *catalog*
  (coerce (append (loop for scope in '("survey" "world" "both" "ambiguous") append
                    (loop for axis in '("x" "y") append
                      (loop for value in '("open" "wrap") collect (format nil "~a-~a-~a" scope axis value))))
                  '("question" "conflict" "unsupported")) 'vector))

(defun intent-context (text)
  (obj "base" (head) "world" (world-document (load-revision (head)))
       "catalog" *catalog* "request" text
       "policy" "Only survey-edge may be published. World and both are hypothetical."
       "omitted" #("frames" "notes" "reports" "decision history")))

(defun command-choice (text)
  ;; Closed forms only. Extra clauses, negations and competing axes never
  ;; become a patch through substring matches.
  (let ((s (string-downcase (string-trim '(#\Space #\Tab #\.) text))))
    (flet ((has (part) (search part s)))
      (cond
        ((and (or (has "keep ") (has "preserve "))
              (or (has "tick one") (has "first step"))
              (some #'has '("empty" "zero" "die" "kill" "remove every live"))) "conflict")
        ((some #'has '("diagonal" "identity" "third cell state" "reverse time" "stochastic" "hexagonal"))
         "unsupported")
        (t
         (loop for (axis direction pair hyphen from) in
               '(("x" "horizontal" "left and right" "left-right" "left to right")
                 ("y" "vertical" "top and bottom" "top-bottom" "top to bottom")) do
           (dolist (scope '("survey" "world" "both"))
             (dolist (value '("wrap" "open"))
               (when (equal s (format nil "~a ~a ~a" value scope axis))
                 (return-from command-choice (format nil "~a-~a-~a" scope axis value)))))
           (when (any-of s (format nil "stop joining colonies across the ~a edges" pair)
                           (format nil "open the ~a seam for colony counting" direction)
                           (format nil "count colonies without crossing the ~a seam" direction)
                           (format nil "do not wrap the survey from ~a" from)
                           (format nil "exclude ~a seam links from colony counting" hyphen))
             (return-from command-choice (format nil "survey-~a-open" axis)))
           (when (any-of s (format nil "stop wrapping the ~a edges" pair)
                           (format nil "disconnect the ~a edges" pair)
                           (format nil "open the ~a seam" direction)
                           (format nil "turn off ~a wrapping" direction)
                           (format nil "remove the ~a seam" hyphen)
                           (format nil "do not wrap from ~a" from))
             (return-from command-choice (format nil "ambiguous-~a-open" axis))))
         "question")))))

(defun live-response (context model seed retry)
  (let* ((body (json (obj "context" context "model" model "seed" seed "repair" retry)))
         (path (namestring (merge-pathnames "src/local_model.py" *root-dir*))))
    (handler-case
        (sb-ext:with-timeout 30
          (parse-json (uiop:run-program (list "python3" path) :input (make-string-input-stream body) :output :string)))
      (sb-ext:timeout () (obj "error" "TIMEOUT"))
      (error (e) (obj "error" "LOCAL_MODEL_UNAVAILABLE" "detail" (princ-to-string e))))))

(defun read-choice (raw)
  (handler-case
      (progn
        (ensure-that (and (stringp raw) (<= (length raw) 4096)) "INVALID_SPEC" "Response length")
        (let ((answer (parse-json raw)))
          (shape answer "choice")
          (find (field answer "choice") *catalog* :test #'equal)))
    (diagnostic () nil)))

(defun interpret-text (context model seed recording)
  (let ((attempts nil) (base (field context "base")) (text (field context "request")))
    (when recording
      (ensure-that (and (hash-table-p recording) (equal base (field recording "base"))
                        (equal text (field recording "request"))
                        (or (not (field recording "context"))
                            (equal (field recording "context") (digest "intent/1" context)))
                        (arrayp1 (field recording "attempts"))
                        (<= 1 (length (field recording "attempts")) 2))
                   "INVALID_RECORDING" "Base, request or attempts mismatch"))
    (dotimes (retry 2)
      (let* ((entry
               (cond (model (live-response context model seed retry))
                     (recording (when (< retry (length (field recording "attempts")))
                                  (aref (field recording "attempts") retry)))
                     (t (obj "raw" (json (obj "choice" (command-choice text))))))))
        (unless (hash-table-p entry) (return))
        (when recording
          (ensure-that (and (<= (length (json entry)) 8192)
                            (or (not (field entry "output_sha256"))
                                (and (stringp (field entry "raw"))
                                     (equal (field entry "output_sha256") (sha (utf8 (field entry "raw")))))))
                       "INVALID_RECORDING" "Response length or checksum"))
        (push entry attempts)
        (when (field entry "error") (return))
        (let ((choice (read-choice (field entry "raw"))))
          (when choice
            (return-from interpret-text (values choice (coerce (nreverse attempts) 'vector)))))))
    (values nil (coerce (nreverse attempts) 'vector))))
