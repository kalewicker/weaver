(in-package :weaver)

(defun checked-choice (control proposed)
  ;; A classifier has no authority to resolve scope or waive commitments.
  (cond ((null proposed) "error")
        ((equal control proposed) control)
        ((or (uiop:string-prefix-p "ambiguous-" control)
             (any-of control "conflict" "unsupported")) control)
        (t "question")))

(defun response-for (choice text run tick)
  (let ((base (head)))
    (cond
      ((equal choice "error")
       (obj "kind" "error" "base" base "detail" "No valid classification. Inspect the recorded attempts."))
      ((equal choice "unsupported")
       (obj "kind" "unsupported" "base" base "boundary" "Only binary-grid/1 edge axes are editable."))
      ((equal choice "question")
       (obj "kind" "question" "base" base "affected" #("motion-edge" "survey-edge")
            "question" "Which boundary, axis and value? Specify survey, world or both, x or y, and open or wrap."))
      ((equal choice "conflict")
       (let* ((w (load-revision base)) (frames (frames-for w run))
              (k (position 1 (field run "frames") :key (lambda (r) (field r "tick"))))
              (population (and k (observe w (aref frames k) "population"))))
         (obj "kind" "question" "base" base "affected" #("step" "population")
              "question" "Keep the saved trajectory or fork a new experiment?"
              "conflict" (if (and population (plusp population))
                             (obj "commitment" "preserve trajectory" "tick" 1 "population" population
                                  "requested" 0 "blob" (field (aref (field run "frames") k) "blob"))
                             :null))))
      (t
       (destructuring-bind (scope axis value) (uiop:split-string choice :separator "-")
         (let* ((ambiguous (equal scope "ambiguous"))
                (options (map 'vector
                              (lambda (s)
                                (obj "name" s "assumptions" (vector (format nil "Apply to ~a" s))
                                     "patch" (choice-patch s axis value text)))
                              (if ambiguous '("survey" "world" "both") (list scope))))
                (evidence (measure-intent options run tick)))
           (if ambiguous
               (obj "kind" "alternatives" "base" base "options" options "evidence" evidence
                    "question" "Change colony counting, cell motion, or both?")
               (obj "kind" "patch" "base" base "options" options "evidence" evidence))))))))

(defun intent-map (key)
  (or (field *refs* key) (setf (gethash key *refs*) (obj))))

(defun investigate (name text run-name &key tick model (seed 11) recording)
  (name-ok name)
  (ensure-that (and (stringp text) (<= 1 (length text) 1024) (not (and model recording)))
               "INVALID_SPEC" "Expected 1–1024 characters and one adapter")
  (when model
    (ensure-that (and (equal model "qwen2.5:0.5b") (not (uiop:getenv "WEAVER_OFFLINE")))
                 "UNAVAILABLE_TARGET" "Live adapter requires the local qwen2.5:0.5b profile and online mode"))
  (ensure-that (not (field (intent-map "intents") name)) "NAME_EXISTS" "~a" name)
  (let* ((id (lookup "runs" run-name)) (run (fetch "runs" id))
         (context (intent-context text)) (control (command-choice text))
         (adapter (cond (model "local") (recording "recorded") (t "grammar"))))
    (multiple-value-bind (raw attempts) (interpret-text context model seed recording)
      (let* ((selected (checked-choice control raw))
             (response (response-for selected text run tick))
             (decision (obj "name" name "base" (head) "run" id "owner" "local"
                            "status" "pending" "request" text "adapter" adapter
                            "context" (digest "intent/1" context) "attempts" attempts
                            "classifier" (or raw :null) "control" control "selected" selected
                            "response" response)))
        (bind-name "intents" name (store "proposals" decision))
        decision))))

(defun decision-record (name)
  (ensure-that (field *refs* "intents") "MISSING_EVIDENCE" "No recorded intents")
  (let* ((id (lookup "intents" name)) (record (fetch "proposals" id))
         (disposition (and (field *refs* "dispositions") (field (field *refs* "dispositions") name))))
    (when disposition
      (let ((choice (fetch "proposals" disposition)))
        (setf (gethash "status" record) (field choice "status")
              (gethash "disposition" record) choice)))
    (let ((revision (and (field *refs* "intent-commits") (field (field *refs* "intent-commits") name))))
      (when revision
        (setf (gethash "status" record) "published" (gethash "revision" record) revision)))
    record))

(defun decide (name choice draft reason)
  (let* ((record (decision-record name)) (options (field (field record "response") "options"))
         (candidate (find choice options :test #'equal :key (lambda (c) (field c "name"))))
         (decline (equal choice "decline")))
    (ensure-that (equal "pending" (field record "status")) "ALREADY_DECIDED" "~a" name)
    (ensure-that (and (stringp reason) (<= 1 (length reason) 512)) "INVALID_SPEC" "Give a rationale")
    (unless decline
      (current-base (field record "base"))
      (ensure-that (and candidate (equal "reviewable" (field candidate "status")))
                   "PRESERVATION_FAILED" "Only a changed survey can enter review")
      (propose (field candidate "patch") draft)
      (intent-map "intent-drafts")
      (bind-name "intent-drafts" draft name))
    (intent-map "dispositions")
    (bind-name "dispositions" name
               (store "proposals"
                      (obj "decision" (lookup "intents" name) "choice" choice "reason" reason
                           "draft" (if decline :null draft) "status" (if decline "declined" "staged"))))
    (decision-record name)))
