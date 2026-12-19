from app.core.security import hash_password, issue_token, token_user_id, verify_password


def test_password_hashes_use_distinct_salts():
    password = "a-strong-test-password"
    first = hash_password(password)
    second = hash_password(password)
    assert first != second
    assert verify_password(password, first)
    assert not verify_password("another-password", first)


def test_token_carries_user_id():
    assert token_user_id(issue_token(42)) == 42
