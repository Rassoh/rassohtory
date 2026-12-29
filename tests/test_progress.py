from aegis import progress


def test_nothing_saved_yet(tmp_path):
    path = tmp_path / "progress.json"
    assert progress.load(path)["missions"] == {}
    assert not path.exists()


def test_pending_and_failed_checks_do_not_complete_a_mission(tmp_path):
    path = tmp_path / "progress.json"
    progress.record_checks("mission_01", "pending", 0, 5, "a", path)
    progress.record_checks("mission_01", "failed", 4, 5, "b", path)
    assert progress.load(path)["missions"]["mission_01"] == {
        "completed": False, "status": "failed", "passed": 4, "total": 5,
        "checked_hash": "b", "passed_hash": None,
    }


def test_completion_is_kept_after_a_later_failure(tmp_path):
    path = tmp_path / "progress.json"
    progress.record_checks("mission_01", "passed", 5, 5, "a", path)
    progress.record_checks("mission_01", "failed", 1, 5, "b", path)
    entry = progress.load(path)["missions"]["mission_01"]
    assert entry["completed"] and entry["status"] == "failed"
    assert (entry["passed_hash"], entry["checked_hash"]) == ("a", "b")


def test_settings_and_best_score(tmp_path):
    path = tmp_path / "progress.json"
    progress.save_settings(seed=42, delay=0, path=path)
    for cents in (-5, 4, 2):
        progress.record_score("tutorial", cents, path)
    saved = progress.load(path)
    assert (saved["last_seed"], saved["last_delay"]) == (42, 0)
    assert saved["best_scores"] == {"tutorial": 4}


def test_damaged_file_is_set_aside(tmp_path):
    path = tmp_path / "progress.json"
    path.write_text("{oops")
    assert progress.load(path)["missions"] == {}
    assert (tmp_path / "progress.damaged.json").exists()
