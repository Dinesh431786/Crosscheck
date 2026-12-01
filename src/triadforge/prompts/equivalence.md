A mutation-testing run left some mutants alive: small edits to a feature's reference
implementation that the acceptance tests did not detect. For each surviving mutant, decide whether
it is *equivalent* — i.e. it cannot change any behaviour the specification promises (dead code,
redundant check, unreachable branch, cosmetic string in a docstring, behaviour outside the
specification's scope). A mutant that changes specified behaviour is NOT equivalent, even if the
tests missed it. Be strict: when unsure, answer not equivalent.
