# Operations

Workflow Kit keeps deterministic work inside the harness whenever the policy
allows local validation. Planning, cache accounting, document block replacement,
and metric serialization are intended to run before the model receives context.

The compact context path should include only the selected block window, the
policy lane, and the failure category for unsuccessful benchmark rows.
