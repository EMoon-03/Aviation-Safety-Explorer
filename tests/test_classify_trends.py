from avsafe import classify, trends


def test_train_predict_roundtrip(loaded, cfg):
    result = classify.train(loaded, cfg.model_dir, min_examples=20)
    assert result.n_train == 480 and result.n_test == 120
    assert result.macro_f1 > 0.8  # synthetic data is easy; real data will score lower
    assert (cfg.model_dir / classify.MODEL_FILE).exists()

    assert classify.predict_unlabeled(loaded, cfg.model_dir, source="asrs") == 150
    assert classify.predict_unlabeled(loaded, cfg.model_dir, source="asrs") == 0  # already done
    labels = {r[0] for r in loaded.execute("SELECT DISTINCT label FROM predictions")}
    assert labels <= set(result.labels)


def test_time_ordered_split_holds_out_newest(loaded, cfg):
    rows = classify._training_rows(loaded, 20)
    dates = [r["event_date"] for r in rows]
    assert dates == sorted(dates)


def test_p_chart_flags_injected_spike(loaded):
    points = trends.p_chart(loaded, "Aircraft-Aircraft power plant", "ntsb")
    flagged = {p.month for p in points if p.flagged}
    assert {"2023-06", "2023-07", "2023-08"} <= flagged
    assert len(flagged) <= 8  # a 3-sigma chart should rarely fire on normal months
    for p in points:
        assert 0 <= p.share <= 1 and p.share == p.count / p.n
