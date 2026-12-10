from app.artifacts.store import ArtifactStore, input_fingerprint


def test_artifact_hash_and_fingerprint_are_reusable(db):
    store = ArtifactStore(".test-artifacts")
    result = {"score": 0.75, "waveform": [0, 1, 0]}
    fingerprint = input_fingerprint(
        "screen", "synthetic", {"candidate_id": "first", "seed": "one", "parameters": {"r": 1000}}
    )
    same_input = input_fingerprint(
        "screen", "synthetic", {"candidate_id": "second", "seed": "two", "parameters": {"r": 1000}}
    )
    assert fingerprint == same_input
    digest = store.put(db, result, {"input_fingerprint": fingerprint})
    db.commit()
    assert store.get(db, digest) == result
    assert store.find_cached(db, same_input) == (digest, result)
    assert store.put(db, result, {"input_fingerprint": fingerprint}) == digest
