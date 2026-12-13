"""BrainFeeder API server: accounts, chats, skills, materials and agent settings over HTTP.

Runs in Docker next to PostgreSQL (see docker-compose.yml). AI requests are NOT proxied:
the desktop app calls the providers itself with keys that never leave the user's device.
"""
