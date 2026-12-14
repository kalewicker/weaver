(asdf:defsystem "weaver"
  :depends-on ("sb-posix")
  :serial t
  :components ((:file "src/core") (:file "domains/grid/schema")
               (:file "domains/grid/observe") (:file "domains/grid/step") (:file "evaluator/e00")
               (:file "src/store") (:file "src/change") (:file "domains/grid/run")
               (:file "src/reports") (:file "src/cli")))
