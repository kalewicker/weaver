bin/weaver init demo --world examples/seam/world.json --tag R0
bin/weaver check demo --revision R0
bin/weaver run demo --revision R0 --request examples/seam/request.json --target reference --name run-01
bin/weaver observe demo --run run-01 --revision R0 --query colonies --pin original
bin/weaver propose demo --patch examples/seam/open-survey-x.json --name survey
bin/weaver preview demo --draft survey --run run-01 --no-replay --no-build
bin/weaver commit demo --draft survey --expect R0 --tag R1
bin/weaver observe demo --run run-01 --revision R1 --query colonies --pin revised --no-replay
bin/weaver compare demo original revised --first-difference
bin/weaver explain demo revised --tick 0
bin/weaver verify demo --suite E00
bin/weaver restore demo --revision R0 --expect R1
