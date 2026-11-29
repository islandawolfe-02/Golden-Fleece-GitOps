# Golden-Fleece-GitOps

The deploy repo for the Golden Fleece Quest capstone (P5): Kustomize manifests, Argo CD
Applications, policy checks and runbooks.

- Nothing is deployed from the work laptop. This repo is only edited and checked here; the owner
  applies it to the minikube cluster on the Mac.
- No secrets are stored here. They are created by hand on the Mac.
- The plan is `golden-fleece-gitops.md` in the base Capstone folder (build order in section 11).
- Run the checks: `bash scripts/run-tests.sh all`.
