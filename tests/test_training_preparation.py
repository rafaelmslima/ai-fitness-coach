"""Empacotamento não pode promover registros pendentes nem imputar ausências."""

import hashlib
import json

import numpy as np
import pytest

import scripts.prepare_training_data as preparation


@pytest.fixture
def approved_fixture(tmp_path, monkeypatch):
    root = tmp_path
    monkeypatch.setattr(preparation, "ROOT", root)
    monkeypatch.setattr(preparation, "OUT", root / "data/processed/prepared")
    monkeypatch.setattr(preparation, "validate_sources", lambda m, r: None)
    approved = [{"id": f"w16-row{i:03d}", "session":"w16", "exercise":exercise,
                 "video_frames":{"start":0,"end":119},"repetitions":None}
                for i,exercise in enumerate(("squats","bicep_curls","jumping_jacks"),1)]
    monkeypatch.setattr(preparation, "approved_segments", lambda m: approved)
    manifest=root/"docs/manifests/w16_selection_v2.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{}')
    source=root/"data/processed/features/w16/v2/window_features.npz"
    source.parent.mkdir(parents=True)
    values=np.ones((3,36)); valid=np.ones_like(values,dtype=bool)
    values[2,0]=np.nan;valid[2,0]=False
    data={"values":values,"valid":valid,"feature_names":np.asarray([f"feature{i}" for i in range(36)]),
          "participant_id":np.full(3,5),"session":np.full(3,"w16"),"segment_id":np.asarray([s["id"] for s in approved]),
          "exercise":np.asarray([s["exercise"] for s in approved]),"frame_start":np.zeros(3,dtype=int),"frame_end":np.full(3,29)}
    np.savez_compressed(source,**data)
    human=root/"docs/reports/w16_features_human_review_v1.json"
    human.parent.mkdir(parents=True)
    def receipt():
        human.write_text(json.dumps({"source":{"window_features_npz_sha256":hashlib.sha256(source.read_bytes()).hexdigest()},
                                     "scope":{"exploratory_classification_experiments_authorized":True}}))
    receipt()
    return root,source,data,receipt


def test_approved_packaging_keeps_missing_values_and_uses_explicit_complete_subset(approved_fixture):
    root,source,_,_=approved_fixture
    before=source.read_bytes()
    r=preparation.approved_dataset({"session_split":{"w16":"train"}})
    assert r["approved_segments"]==3 and r["pending_segments_included"]==0
    assert r["all_approved_windows"]["rows"]==3
    assert r["complete_case_subset"]["rows"]==2
    with np.load(root/r["all_approved_windows"]["path"],allow_pickle=False) as z:
        assert np.isnan(z["values"][2,0]) and not z["valid"][2,0]
        assert z["split"].tolist()==["train"]*3
        assert z["values"].dtype.kind=='f' and z["values"].shape[1]==36
    assert source.read_bytes()==before and not r["training_performed"]


@pytest.mark.parametrize("change",["pending_id","wrong_class","outside_bounds","wrong_participant","wrong_hash"])
def test_unapproved_or_changed_source_never_enters_dataset(approved_fixture,change):
    root,source,data,receipt=approved_fixture
    if change=='pending_id':data['segment_id'][0]='w16-row999'
    elif change=='wrong_class':data['exercise'][0]='other'
    elif change=='outside_bounds':data['frame_end'][0]=120
    elif change=='wrong_participant':data['participant_id'][0]=6
    else:data['values'][0,0]=999
    np.savez_compressed(source,**data)
    if change!='wrong_hash':receipt()
    with pytest.raises(ValueError):preparation.approved_dataset({"session_split":{"w16":"train"}})
    assert not (root/'data/processed/prepared/approved').exists()
