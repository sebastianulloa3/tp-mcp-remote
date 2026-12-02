import tp_export_convert as cv

RPE = {"primaryIntensityMetric": "rpe", "structure": [
    {"type": "repetition", "length": {"value": 3, "unit": "repetition"}, "steps": [
        {"name": "Hard", "length": {"value": 300, "unit": "second"}, "targets": [{"minValue": 6, "maxValue": 7}],
         "intensityClass": "active"},
        {"name": "Easy", "length": {"value": 120, "unit": "second"}, "targets": [{"minValue": 2, "maxValue": 3}],
         "intensityClass": "rest"}]}]}


def test_rpe_queda_como_texto_sin_inventar_zonas():
    txt = cv.structure_to_text(RPE)
    assert txt.startswith("3x\n- 5m Hard RPE 6-7")
    assert "%" not in txt and "Z" not in txt.replace("Easy", "")


def test_fc_maxima_y_lap():
    st = {"primaryIntensityMetric": "percentOfMaxHr", "structure": [{"type": "step", "steps": [
        {"length": {"value": 600, "unit": "second"}, "targets": [{"minValue": 60, "maxValue": 70}],
         "openDuration": True}]}]}
    assert cv.structure_to_text(st) == "- 10m 60-70% HR (lap)"


def test_descanso_omitido_y_dia_de_plan_desde_cero():
    assert cv.convert_session({"workoutTypeId": 7, "title": "Off"}, "x")[0] is None
    w, st = cv.convert_session({"workoutTypeId": 3, "title": "🏃 Rodaje", "planDay": 1, "durationHours": 0.5,
                                "structure": RPE}, "x")
    assert w["day"] == 0 and w["name"] == "Rodaje" and w["moving_time"] == 1800 and st == "estructurada"
    assert "[tp:h" in w["description"]


def test_huella_estable():
    s = {"workoutTypeId": 3, "title": "A", "structure": RPE}
    assert cv.session_id(s) == cv.session_id(dict(s))
    assert cv.session_id(s) != cv.session_id({**s, "planDay": 2})
