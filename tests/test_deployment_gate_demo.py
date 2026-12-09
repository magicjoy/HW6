"""Temporary, intentional CI failure for the HW6 deployment-gate demonstration.

This commit will be reverted once GitHub confirms build and deploy are skipped.
"""


def test_intentional_failure_demonstrates_deployment_gate():
    assert False, "HW6 gate demo: this failure must block Docker build and deployment"
