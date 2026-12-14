(defpackage :weaver (:use :cl))
(in-package :weaver)

(define-condition diagnostic (error)
  ((code :initarg :code :reader code)
   (detail :initarg :detail :reader detail)))
(defun fail (code fmt &rest args)
  (error 'diagnostic :code code :detail (apply #'format nil fmt args)))

(defun main (args)
  (if (equal args '("version"))
      (write-line "{\"version\":1}")
      (fail "INVALID_COMMAND" "Unknown command")))
