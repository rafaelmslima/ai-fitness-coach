"""Robustez controlada da v2; sem usar referências MM-Fit como teste cego."""
from dataclasses import replace
from pathlib import Path
import numpy as np
import pytest

from src.counting.counter_v2 import AdaptiveConfig, count_repetitions_v2, consolidate_arms
from src.features.extraction import FEATURE_NAMES


def series(exercise, phases):
    pieces=[]
    for phase,n in phases:
        v=np.zeros((n,9),float)
        if exercise=='squats':v[:,:2]=175 if phase=='base' else (90 if phase=='target' else 135)
        elif exercise=='bicep_curls':
            v[:,2:4]=170
            if phase in ('left','both'):v[:,2]=30
            if phase in ('right','both'):v[:,3]=30
        else:
            v[:,4:6]=20 if phase=='base' else 140
            v[:,6]=.2 if phase=='base' else 1.2
        pieces.append(v)
    v=np.concatenate(pieces)
    return v,np.arange(len(v))*1000/30,np.ones_like(v,bool)


def run(exercise,data,**kwargs):
    return count_repetitions_v2(exercise,*data,feature_names=FEATURE_NAMES,**kwargs)


@pytest.mark.parametrize('exercise,target',[('squats','target'),('bicep_curls','both'),('jumping_jacks','target')])
def test_adaptive_complete_cycle_and_determinism(exercise,target):
    data=series(exercise,[('base',15),(target,15),('base',15)])
    before=[x.copy() for x in data]
    a,b=run(exercise,data),run(exercise,data)
    assert a.repetitions==1 and a.to_dict()==b.to_dict()
    assert all(np.array_equal(x,y) for x,y in zip(data,before))


def test_projected_asymmetry_is_normalized_per_knee_without_anatomical_claim():
    data=series('squats',[('base',15),('target',15),('base',15)])
    data[0][:,0]=.6*data[0][:,0]+65
    assert run('squats',data).repetitions==1


def test_alternating_arms_count_independently_then_consolidate():
    data=series('bicep_curls',[('base',15),('left',15),('base',15),('right',15),('base',15),('left',15),('base',15),('right',15),('base',15)])
    r=run('bicep_curls',data)
    assert r.repetitions==4 and r.motion_mode=='alternating'
    assert r.per_arm['left']['repetitions']==r.per_arm['right']['repetitions']==2


def test_simultaneous_pair_never_counts_twice():
    r=run('bicep_curls',series('bicep_curls',[('base',15),('both',15),('base',15),('both',15),('base',15)]))
    assert r.repetitions==2 and r.motion_mode=='bilateral'
    assert len(r.events)==2 and all(e['arms']==['left','right'] for e in r.events)
    assert r.per_arm['left']['repetitions']==r.per_arm['right']['repetitions']==2


def test_mixed_modalities_abstain_instead_of_adding_arbitrarily():
    r=run('bicep_curls',series('bicep_curls',[('base',15),('both',15),('base',15),('left',15),('base',15)]))
    assert r.repetitions is None and r.motion_mode=='mixed'
    assert r.per_arm['left']['repetitions']==2


BILATERAL_3_PLUS_LEFT = [('base',15),('both',15),('base',15),('both',15),('base',15),('both',15),
                         ('base',15),('left',15),('base',15)]


def test_dominant_pairs_are_counted_and_the_unpaired_move_is_reported():
    r=run('bicep_curls',series('bicep_curls',BILATERAL_3_PLUS_LEFT))
    assert r.status=='ok' and r.repetitions==3 and r.motion_mode=='bilateral_partial'
    assert len(r.events)==3 and all(e['arms']==['left','right'] for e in r.events)
    assert r.per_arm['left']['repetitions']==4 and r.per_arm['right']['repetitions']==3
    unpaired=[w for w in r.warnings if w.startswith('[UNPAIRED_NOT_COUNTED]')]
    assert len(unpaired)==1
    assert 'braço esquerdo' in unpaired[0] and 'flexione o braço direito' in unpaired[0]
    assert ' s,' in unpaired[0] and not any(w.startswith('[INCONCLUSIVE]') for w in r.warnings)


def test_partial_count_can_be_disabled_or_blocked_by_mode():
    data=series('bicep_curls',BILATERAL_3_PLUS_LEFT)
    assert run('bicep_curls',data,config=AdaptiveConfig(max_unpaired_per_pair=0)).repetitions is None
    assert run('bicep_curls',data,config=AdaptiveConfig(curl_mode='alternating')).repetitions is None
    assert run('bicep_curls',data,config=AdaptiveConfig(curl_mode='bilateral')).repetitions==3
    with pytest.raises(ValueError):
        AdaptiveConfig(max_unpaired_per_pair=1)


def test_two_unpaired_moves_among_three_pairs_still_abstain():
    phases=BILATERAL_3_PLUS_LEFT+[('right',15),('base',15)]
    r=run('bicep_curls',series('bicep_curls',phases))
    assert r.repetitions is None and r.motion_mode=='mixed'


def test_explicit_mode_mismatch_is_not_silently_relabelled():
    data=series('bicep_curls',[('base',15),('left',15),('base',15),('right',15),('base',15)])
    assert run('bicep_curls',data,config=AdaptiveConfig(curl_mode='bilateral')).repetitions is None


@pytest.mark.parametrize('exercise',[ 'squats','jumping_jacks','bicep_curls'])
def test_stationary_observable_base_is_zero_without_activity_detection(exercise):
    assert run(exercise,series(exercise,[('base',60)])).repetitions==0


def test_small_noise_cannot_be_amplified_into_full_repetitions():
    data=series('squats',[('base',120)])
    data[0][:,:2]+=np.sin(np.arange(120))[:,None]*2
    assert run('squats',data).repetitions==0


def test_single_spikes_do_not_confirm_a_cycle():
    data=series('squats',[('base',120)])
    data[0][[20,50,80],:2]=80
    assert run('squats',data).repetitions is None  # Range robusto insuficiente; não inventar ciclos.


def test_zero_tolerance_restores_reset_and_preserves_raw_nan():
    data=series('squats',[('base',15),('target',15),('base',15)])
    data[0][20,0]=np.nan;data[2][20,0]=False
    r=run('squats',data,config=AdaptiveConfig(max_invalid_run_frames=0))
    assert r.repetitions is None and not r.events
    assert np.isnan(r.diagnostics['raw_features'][20,0])


@pytest.mark.parametrize("exercise,target,feature", [
    ("squats", "target", 0), ("bicep_curls", "both", 2), ("jumping_jacks", "target", 4),
])
@pytest.mark.parametrize("missing", [1, 2, 3])
def test_short_invalid_run_at_peak_preserves_observed_cycle(exercise, target, feature, missing):
    data = series(exercise, [("base", 15), (target, 15), ("base", 15)])
    assert run(exercise, data).repetitions == 1
    data[0][22:22 + missing, feature] = np.nan
    data[2][22:22 + missing, feature] = False
    temporal = np.ones_like(data[2])
    temporal[22:23 + missing, feature] = False
    out = run(exercise, data, temporal_valid=temporal)
    assert not out.diagnostics["required_valid"][22:22 + missing].any()
    if missing <= 2:
        assert out.repetitions == 1
        assert not out.diagnostics["reset"].any()
        assert out.diagnostics["summary"]["held_invalid_frames"] == missing
        activation = out.diagnostics["activation"]
        assert np.isnan(activation[22:22 + missing, 0] if exercise == "bicep_curls" else activation[22:22 + missing]).all()
    else:
        assert out.repetitions is None and out.diagnostics["reset"][22]


def test_short_invalid_run_requires_two_observed_endpoints_and_continuous_clock():
    data = series("squats", [("base", 15), ("target", 15), ("base", 15)])
    data[2][[0, 22, 44], 0] = False
    data[1][23:] += 250
    out = run("squats", data)
    assert out.repetitions is None
    assert out.diagnostics["reset"][[0, 22, 44]].all()
    assert out.diagnostics["summary"]["held_invalid_frames"] == 0


@pytest.mark.parametrize('kind',['frame','time','mask'])
def test_no_virtual_cycle_across_a_gap(kind):
    data=series('squats',[('base',15),('target',15),('base',15)])
    frames=np.arange(len(data[0]));temporal=np.ones_like(data[2])
    if kind=='frame':frames[22:]+=2
    elif kind=='time':data[1][22:]+=1000
    else:temporal[22,:2]=False
    r=run('squats',data,frame_index=frames,temporal_valid=temporal)
    assert r.repetitions is None and not r.events


@pytest.mark.parametrize('phases',[[('base',20),('target',20)],[('target',20),('base',20)]])
def test_no_completed_cycle_created_at_clip_boundaries(phases):
    assert run('squats',series('squats',phases)).repetitions==0


def test_only_arms_opening_is_not_a_jumping_jack():
    data=series('jumping_jacks',[('base',15),('target',15),('base',15)])
    data[0][:,6]=.2
    assert run('jumping_jacks',data).repetitions is None


def test_missing_wrist_dependent_elbows_do_not_invalidate_jacks():
    data=series('jumping_jacks',[('base',15),('target',15),('base',15)])
    data[0][:,2:4]=np.nan;data[2][:,2:4]=False
    assert run('jumping_jacks',data).repetitions==1


def test_unknown_class_order_and_nonmonotonic_time_rejected():
    data=series('squats',[('base',60)])
    with pytest.raises(ValueError):run('unknown',data)
    with pytest.raises(ValueError):count_repetitions_v2('squats',*data,feature_names=FEATURE_NAMES[::-1])
    data[1][10]=data[1][9]
    with pytest.raises(ValueError):run('squats',data)


def test_empty_input_inconclusive():
    assert run('squats',(np.empty((0,9)),np.empty(0),np.empty((0,9),bool))).repetitions is None


def test_metrics_keep_abstentions_separate_from_numeric_error():
    from src.counting.refinement import summary_metrics
    rows=[{'human_count':2,'prediction':None},{'human_count':2,'prediction':1},{'human_count':1,'prediction':1}]
    m=summary_metrics(rows,'prediction')
    assert m['numeric_outputs']==2 and m['inconclusive_outputs']==1
    assert m['numeric_coverage']==pytest.approx(2/3)
    assert m['mae_on_numeric']==.5 and m['exact_percent_on_numeric']==50
    assert m['exact_percent_over_all_references']==pytest.approx(100/3)


def test_training_loader_excludes_validation_and_original_test(monkeypatch):
    from src.counting import refinement
    root=Path(__file__).resolve().parents[1]
    if not (root/refinement.INVENTORY).is_file():
        pytest.skip('Requer dados científicos locais.')
    original=refinement.read_npz;loaded=set()
    def guarded(path):
        data=original(path)
        if 'participant_id' in data:
            people=set(data['participant_id'].tolist())
            assert people <= {0,1,2,5,8};loaded.update(people)
        return data
    monkeypatch.setattr(refinement,'read_npz',guarded)
    assert len(refinement.load_group(root,'train'))==43
    assert loaded=={0,1,2,5,8}
    with pytest.raises(ValueError):refinement.load_group(root,'test')
