import pandas as pd

from ytcollector.lang_prefilter.sampling import deterministic_sample, sample_key


def make_df(n_keep=50, n_discard=30):
    rows = [{"video_id": f"k{i:03d}", "decision": "keep", "fmt": "shorts" if i % 2 else "rv"} for i in range(n_keep)]
    rows += [{"video_id": f"d{i:03d}", "decision": "discard", "fmt": "rv"} for i in range(n_discard)]
    return pd.DataFrame(rows)


def ids(df):
    return df["video_id"].tolist()


def test_same_seed_gives_same_sample():
    df = make_df()
    first = deterministic_sample(df, size_per_stratum=10, seed=7)
    second = deterministic_sample(df, size_per_stratum=10, seed=7)
    assert ids(first) == ids(second)


def test_sample_does_not_depend_on_row_order():
    df = make_df()
    shuffled = df.sample(frac=1.0, random_state=123).reset_index(drop=True)
    assert ids(deterministic_sample(df, size_per_stratum=10, seed=7)) == ids(
        deterministic_sample(shuffled, size_per_stratum=10, seed=7)
    )


def test_different_seed_gives_different_sample():
    df = make_df()
    assert set(ids(deterministic_sample(df, size_per_stratum=10, seed=7))) != set(
        ids(deterministic_sample(df, size_per_stratum=10, seed=8))
    )


def test_sample_size_per_stratum():
    sample = deterministic_sample(make_df(), size_per_stratum=10, seed=7)
    assert sample["decision"].value_counts().to_dict() == {"keep": 10, "discard": 10}


def test_small_stratum_is_taken_whole():
    sample = deterministic_sample(make_df(n_keep=50, n_discard=3), size_per_stratum=10, seed=7)
    assert sorted(sample.loc[sample["decision"] == "discard", "video_id"]) == ["d000", "d001", "d002"]


def test_sample_is_stable_when_corpus_grows():
    """Um vídeo novo só desloca alguém da amostra se tiver chave menor."""
    df = make_df()
    before = set(ids(deterministic_sample(df, size_per_stratum=10, seed=7)))
    grown = pd.concat([df, pd.DataFrame([{"video_id": "novo", "decision": "keep", "fmt": "rv"}])])
    after = set(ids(deterministic_sample(grown, size_per_stratum=10, seed=7)))
    assert len(before - after) <= 1


def test_sample_follows_sha256_key_order():
    df = make_df()
    sample = deterministic_sample(df, size_per_stratum=5, seed=7, strata=["decision"])
    discard = sample.loc[sample["decision"] == "discard", "video_id"].tolist()
    expected = sorted(df.loc[df["decision"] == "discard", "video_id"], key=lambda v: sample_key(v, 7))[:5]
    assert discard == expected


def test_multiple_strata_and_no_strata():
    df = make_df()
    by_two = deterministic_sample(df, size_per_stratum=3, seed=1, strata=["decision", "fmt"])
    assert by_two.groupby(["decision", "fmt"]).size().to_dict() == {
        ("discard", "rv"): 3,
        ("keep", "rv"): 3,
        ("keep", "shorts"): 3,
    }
    assert len(deterministic_sample(df, size_per_stratum=4, seed=1, strata=[])) == 4


def test_zero_size_or_empty_input_gives_empty_sample():
    assert deterministic_sample(make_df(), size_per_stratum=0, seed=1).empty
    assert deterministic_sample(make_df(0, 0), size_per_stratum=5, seed=1).empty
