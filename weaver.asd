(asdf:defsystem "weaver"
  :depends-on ("sb-posix")
  :serial t
  :components ((:file "src/core") (:file "domains/grid/schema")))
