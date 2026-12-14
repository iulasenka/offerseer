from offerseer_core.ids import is_ulid, new_ulid


def test_ulid_format():
    u = new_ulid()
    assert len(u) == 26 and is_ulid(u)


def test_ulids_are_unique_and_sorted():
    ids = [new_ulid() for _ in range(5000)]
    assert len(set(ids)) == len(ids)
    assert ids == sorted(ids)


def test_is_ulid_rejects_bad_values():
    assert not is_ulid("")
    assert not is_ulid("I" * 26)  # I, L, O, U are not in Crockford base32
    assert not is_ulid("0" * 25)
