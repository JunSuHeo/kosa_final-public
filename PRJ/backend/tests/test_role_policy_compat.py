from app.accounts import PERMISSIONS, ROLES, read_policy, seed_policy
from app.db import connect


def test_policy_rows_for_unknown_roles_are_ignored():
    # A newer release may add roles to the shared database before every server is updated.
    with connect() as c:
        seed_policy(c)
        before = read_policy(c)
        c.execute("ALTER TABLE studio_role_permissions DROP CONSTRAINT studio_role_permissions_role_check")
        c.execute("INSERT INTO studio_role_permissions(role,permission,enabled) VALUES ('FUTURE_ROLE','plans.read',true)")
        policy = read_policy(c)
        c.rollback()
    assert policy == before
    assert set(policy) == set(ROLES)
    assert all(set(values) == set(PERMISSIONS) for values in policy.values())
