"""Tools JARVIS can use from chat and voice. Every call goes through the permission manager
(core/permissions): safe ones run and are audited, risky ones wait for the user's approval,
and nothing outside this list can run."""
