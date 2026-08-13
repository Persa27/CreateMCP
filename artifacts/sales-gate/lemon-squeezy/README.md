# Lemon Squeezy sandbox evidence

This directory is intentionally empty until a user explicitly authorizes three
sandbox purchases. Do not store API keys, webhook secrets, checkout URLs,
customer data, or license values here.

Before an external sandbox action, run the local environment-name check and
have the user confirm the sandbox product and webhook. Only then create
`human-checkpoint.json` with `record_checkpoint.py`; it records only the
approved scope and a UTC timestamp.
