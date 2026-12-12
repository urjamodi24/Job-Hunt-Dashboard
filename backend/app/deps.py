# Shared FastAPI dependencies.


async def get_current_user_id() -> int:
    # STUB: everyone is the seeded demo user (id=1) until Step 2.
    # Step 2 replaces only this function (read the JWT); routes and tables stay the same,
    # because every query is already scoped by user_id.
    return 1
