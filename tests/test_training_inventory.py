"""Seleção por pessoas e divisões sem vazamento, usando catálogos/CSVs pequenos."""

from copy import deepcopy
import json

import pytest

from src.data.training_inventory import CLASSES, participant_mapping, proposed_split, select_sessions, session_inventory


def session(sid, person, size, counts=(3,3,3)):
    return {"session": sid, "participant_id": person, "video_size_bytes": size,
            "series_by_class": dict(zip(CLASSES, counts))}


def test_official_notebook_mapping_is_parsed_without_executing_code():
    mapping = {f"w{i:02d}": i % 10 for i in range(21)}
    notebook = {"cells": [{"source": ["Workout-Participant ID mapping:\n```\n", repr(mapping), "\n```"]}]}
    assert participant_mapping(notebook) == mapping
    with pytest.raises(ValueError): participant_mapping({"cells": []})


def test_diversity_precedes_series_count_and_duplicate_person_is_not_redownloaded():
    data = [session("w16",5,100), session("a",0,50,(100,100,100)), session("b",0,40),
            session("c",1,45), session("d",2,45)]
    original = deepcopy(data)
    selected = select_sessions(data, {"w16"}, 90)
    assert selected["selected_sessions"] == ["b", "c"]
    assert selected["additional_participants"] == [0,1]
    assert selected["additional_video_bytes"] == 85
    assert data == original


def test_three_class_coverage_preferred_and_missing_class_is_not_invented():
    data = [session("w16",5,10), session("cheap_two",1,20,(3,3,0)), session("full",1,25), session("other",2,30)]
    selected = select_sessions(data, {"w16"}, 55)
    assert selected["selected_sessions"] == ["full","other"]
    assert data[1]["series_by_class"]["jumping_jacks"] == 0


def test_empty_budget_cannot_trigger_download_selection():
    assert select_sessions([session("w16",5,1),session("new",6,2)], {"w16"}, 0)["selected_sessions"] == []


def test_split_groups_every_session_of_a_person_and_has_no_overlap():
    data = [session("w16",5,1),session("w17",6,1),session("w18",7,1),session("w20",9,1),
            session("w19",8,1,(3,4,0)), session("w01",0,1),session("w14",0,1)]
    split = proposed_split(data)
    assert split["session_split"]["w01"] == split["session_split"]["w14"] == "train"
    assert split["session_split"]["w17"] == "validation"
    assert split["participants"]["test"] == [7,9]
    sets = [set(v) for v in split["participants"].values()]
    assert not (sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2])
    with pytest.raises(ValueError): proposed_split(data[:2])


def test_real_small_csv_inventory_preserves_source_and_exact_labels(tmp_path):
    raw=tmp_path/'data/raw/mm-fit/w19'
    raw.mkdir(parents=True)
    path=raw/'w19_labels.csv'
    content=b'0,300,10,squats\n400,700,10,bicep_curls\n'
    path.write_bytes(content)
    zenodo={"files":[{"key":"w19_rgb.mp4","size":123,"checksum":"md5:"+"a"*32,"links":{"self":"https://zenodo.org/file"}}]}
    inventory=session_inventory(tmp_path,zenodo,{"w19":8})
    assert inventory[0]["series_by_class"]=={"squats":1,"bicep_curls":1,"jumping_jacks":0}
    assert inventory[0]["annotations"][0]["csv_record"]==1
    assert path.read_bytes()==content
    path.write_bytes(b'start,end,reps,class\n')
    with pytest.raises(ValueError): session_inventory(tmp_path,zenodo,{"w19":8})
