"""Train and score a retrospective occupancy model from the Ghost Population ZIP."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
from zipfile import ZipFile

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier, ExtraTreesClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedShuffleSplit, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits


KEY = ['site_id', 'species_id', 'wave']
WAVES = ['W0', 'W1', 'W2', 'W3']
SEED = 2412


def table(archive, name, keys, stats):
    with archive.open(name + '.csv') as stream:
        frame = pd.read_csv(stream, dtype=str, keep_default_na=False)
    for column in frame:
        frame[column] = frame[column].str.strip().str.upper()
    clean = frame.drop_duplicates()
    if clean.duplicated(keys).any():
        raise ValueError(f'{name} has conflicting records on {keys}')
    stats[f'{name}_duplicate_rows'] = len(frame) - len(clean)
    return clean.copy()


def numeric(frame, bounds, stats):
    for column, (minimum, maximum) in bounds.items():
        original = frame[column]
        percentages = original.str.endswith('%')
        value = pd.to_numeric(original.str.removesuffix('%'), errors='coerce')
        value.loc[percentages] /= 100
        invalid = value.notna() & ~value.between(minimum, maximum)
        stats[f'{column}_invalid_values'] = int(invalid.sum())
        if percentages.any():
            stats[f'{column}_percentages_converted'] = int(percentages.sum())
        frame[column] = value.mask(invalid)


def load_data(path, labels=True):
    stats = {}
    with ZipFile(path) as archive:
        sites = table(archive, 'sites', ['site_id'], stats)
        species = table(archive, 'species', ['species_id'], stats)
        habitat = table(archive, 'habitat_by_wave', ['site_id', 'wave'], stats)
        surveys = table(archive, 'surveys', ['survey_id'], stats)
        detector = table(archive, 'detector_outputs', ['survey_id', 'species_id'], stats)
        reference = table(archive, 'reference_occupancy', KEY, stats) if labels else None

    numeric(sites, {'elevation_m': (0, np.inf), 'initial_canopy': (0, 1),
                    'initial_isolation': (0, 1)}, stats)
    numeric(species, {'audio_suitability': (0, 1), 'camera_suitability': (0, 1)}, stats)
    habitat_columns = ['canopy_fraction', 'fragmentation', 'disturbance_index', 'water_availability']
    numeric(habitat, dict.fromkeys(habitat_columns, (0, 1)), stats)
    numeric(surveys, {'active_minutes': (0, np.inf), 'scheduled_minutes': (1, np.inf),
                      **dict.fromkeys(['noise_index', 'obstruction_index', 'rain_index'], (0, 1))}, stats)
    excessive_effort = surveys.active_minutes > surveys.scheduled_minutes
    stats['active_minutes_over_schedule'] = int(excessive_effort.sum())
    surveys.loc[excessive_effort, 'active_minutes'] = np.nan
    numeric(detector, {'model_score': (0, 1), 'event_count': (0, np.inf)}, stats)
    detector['reported'] = detector.reported_detection.map({'0': 0, '1': 1, 'FALSE': 0, 'TRUE': 1})

    grid = pd.MultiIndex.from_product([sorted(sites.site_id), sorted(species.species_id), WAVES], names=KEY)
    visits = detector.merge(surveys, on='survey_id', how='left', validate='many_to_one', indicator=True)
    if (visits._merge != 'both').any() or not visits.species_id.isin(species.species_id).all():
        raise ValueError('Detector rows contain unmatched survey or species identifiers')
    if not surveys.site_id.isin(sites.site_id).all() or not surveys.wave.isin(WAVES).all():
        raise ValueError('Survey rows contain unrecognized site or wave identifiers')

    detector_values = ['reported', 'model_score', 'event_count']
    visits.loc[visits.active_minutes.eq(0), detector_values] = np.nan
    visits['usable'] = visits[detector_values].notna().any(axis=1)
    visits['effort'] = visits.active_minutes / visits.scheduled_minutes
    visits['condition'] = visits.noise_index.where(visits.modality.eq('AUDIO'), visits.obstruction_index)
    visits['quality'] = visits.effort * (1 - visits.condition) * (1 - visits.rain_index)
    visits['reported_quality'] = visits.reported * visits.quality
    visits['weighted_score'] = visits.model_score * visits.quality
    visits['score_above_half'] = visits.model_score.ge(.5).astype(float).where(visits.model_score.notna())
    visits['negative_score'] = visits.model_score.where(visits.reported.eq(0))
    visits['positive_score'] = visits.model_score.where(visits.reported.eq(1))

    pooled = visits.groupby(KEY).agg(
        usable=('usable', 'sum'), recorded=('reported', 'count'), hits=('reported', 'sum'),
        hit_rate=('reported', 'mean'), score_count=('model_score', 'count'),
        score_mean=('model_score', 'mean'), score_max=('model_score', 'max'),
        score_median=('model_score', 'median'), score_std=('model_score', 'std'),
        strong_score_rate=('score_above_half', 'mean'),
        negative_score_mean=('negative_score', 'mean'), positive_score_mean=('positive_score', 'mean'),
        event_sum=('event_count', 'sum'), event_max=('event_count', 'max'),
        active_sum=('active_minutes', 'sum'), effort_mean=('effort', 'mean'),
        condition_mean=('condition', 'mean'), rain_mean=('rain_index', 'mean'),
        quality_sum=('quality', 'sum'), hit_quality_sum=('reported_quality', 'sum'),
        weighted_score_sum=('weighted_score', 'sum'),
    ).reindex(grid)
    features = [pooled]
    subsets = {'audio': visits.modality.eq('AUDIO'), 'camera': visits.modality.eq('CAMERA'),
               'f1': visits.firmware.eq('F1'), 'f2': visits.firmware.eq('F2')}
    for name, mask in subsets.items():
        block = visits.loc[mask].groupby(KEY).agg(
            usable=('usable', 'sum'), hit_rate=('reported', 'mean'), hits=('reported', 'sum'),
            score_mean=('model_score', 'mean'), score_max=('model_score', 'max'),
            event_max=('event_count', 'max'), quality_sum=('quality', 'sum'),
            effort_mean=('effort', 'mean'), condition_mean=('condition', 'mean'),
        )
        features.append(block.reindex(grid).add_prefix(name + '_'))

    base = pd.concat(features, axis=1).reset_index()
    base = base.merge(sites.drop(columns='audit_cost'), on='site_id', validate='many_to_one')
    base = base.merge(species.drop(columns='conservation_weight'), on='species_id', validate='many_to_one')
    base = base.merge(habitat, on=['site_id', 'wave'], how='left', validate='many_to_one')
    base = base.set_index(KEY).reindex(grid)
    categories = pd.DataFrame({
        'region': base.region.to_numpy(), 'guild': base.guild.to_numpy(),
        'species': grid.get_level_values('species_id'), 'wave': grid.get_level_values('wave')}, index=grid)
    base = pd.concat([base.drop(columns=['region', 'guild']), pd.get_dummies(categories, dtype=float)], axis=1)

    context = base[['hit_rate', 'score_mean', 'score_max', 'usable', 'quality_sum',
                    'event_max', 'audio_hit_rate', 'camera_hit_rate', 'canopy_fraction', 'disturbance_index']]
    by_population = context.groupby(['site_id', 'species_id'])
    previous = by_population.shift(1).add_prefix('previous_')
    following = by_population.shift(-1).add_prefix('following_')
    broad = context[['hit_rate', 'score_mean', 'quality_sum']]
    broad_groups = broad.groupby(['site_id', 'species_id'])
    available_elsewhere = broad_groups.transform('count') - broad.notna().astype(int)
    mean_elsewhere = (broad_groups.transform('sum') - broad.fillna(0)).div(available_elsewhere.where(available_elsewhere > 0))
    base = pd.concat([base, previous, following, mean_elsewhere.add_prefix('other_waves_')], axis=1)

    stats['zero_effort_visits'] = int(surveys.active_minutes.eq(0).sum())
    stats['usable_detector_rows'] = int(visits.usable.sum())
    if reference is not None:
        reference = reference.set_index(KEY).occupied.map({'0': 0, '1': 1})
        if reference.isna().any() or not reference.index.isin(grid).all():
            raise ValueError('Invalid reference occupancy labels or keys')
    return base, reference, sites.set_index('site_id').region, stats


def scores(y, probability):
    return {
        'roc_auc': roc_auc_score(y, probability),
        'average_precision': average_precision_score(y, probability),
        'brier': brier_score_loss(y, probability),
        'log_loss': log_loss(y, probability),
        'accuracy_at_0_5': accuracy_score(y, probability >= .5),
    }


def candidates(same_wave, all_waves):
    models = {}
    for label, columns in [('same_wave', same_wave), ('retrospective', all_waves)]:
        for penalty in [.025, .1, .5]:
            models[f'{label}_logistic_{penalty}'] = (columns, make_pipeline(
                SimpleImputer(strategy='median', add_indicator=True), StandardScaler(),
                LogisticRegression(C=penalty, max_iter=1000)))
        for leaves in [7, 15]:
            models[f'{label}_boosting_{leaves}'] = (columns, HistGradientBoostingClassifier(
                max_leaf_nodes=leaves, max_iter=170, learning_rate=.06, min_samples_leaf=24,
                l2_regularization=4, early_stopping=False, random_state=SEED))
        models[f'{label}_extra_trees'] = (columns, ExtraTreesClassifier(
            n_estimators=240, min_samples_leaf=5, max_features=.55, random_state=SEED, n_jobs=4))
    return models


def site_interval(y, probability):
    rng = np.random.default_rng(SEED)
    groups = y.index.get_level_values('site_id').to_numpy()
    sites = np.unique(groups)
    indices = [np.flatnonzero(groups == site) for site in sites]
    auc = []
    for _ in range(2000):
        rows = np.concatenate([indices[i] for i in rng.integers(len(sites), size=len(sites))])
        auc.append(roc_auc_score(y.iloc[rows], probability[rows]))
    return np.quantile(auc, [.025, .975]).tolist()


def train(path, destination):
    data, y, region, cleaning = load_data(path)
    all_sites = data.index.get_level_values('site_id')
    cal_sites = y.index.get_level_values('site_id').unique().sort_values()
    split = StratifiedShuffleSplit(n_splits=1, test_size=.2, random_state=SEED)
    develop, test = next(split.split(cal_sites, region.loc[cal_sites]))
    test_sites = cal_sites[test]
    development_sites = cal_sites[develop]
    test_rows = y.index.get_level_values('site_id').isin(test_sites)
    train_y, test_y = y.loc[~test_rows], y.loc[test_rows]
    assert set(train_y.index.get_level_values('site_id')) == set(development_sites)
    train_x, test_x = data.loc[train_y.index], data.loc[test_y.index]
    same_wave = [c for c in data if not c.startswith(('previous_', 'following_', 'other_waves_'))]
    models = candidates(same_wave, data.columns.tolist())
    folds = GroupKFold(4, shuffle=True, random_state=SEED)
    groups = train_y.index.get_level_values('site_id')
    cv = {}
    probabilities = {}
    for name, (columns, model) in models.items():
        probability = cross_val_predict(model, train_x[columns], train_y, groups=groups, cv=folds,
                                        method='predict_proba')[:, 1]
        cv[name] = scores(train_y, probability)
        probabilities[name] = probability
        print(f"{name}: CV Brier {cv[name]['brier']:.4f}, AUC {cv[name]['roc_auc']:.4f}", flush=True)

    ranked = sorted(models, key=lambda name: cv[name]['brier'])
    ensemble = [next(name for name in ranked if family in name)
                for family in ('logistic', 'boosting', 'extra_trees')]
    cv['mean_ensemble'] = scores(train_y, np.mean([probabilities[name] for name in ensemble], axis=0))
    winner = min(cv, key=lambda name: cv[name]['brier'])
    selected = ensemble if winner == 'mean_ensemble' else [winner]
    print(f'Selected {winner} using development Brier score.', flush=True)

    fitted = [(columns, clone(model).fit(train_x[columns], train_y))
              for columns, model in (models[name] for name in selected)]
    probability = predict(fitted, test_x)
    baseline = test_x.hits.fillna(0).gt(0).astype(float)
    test_scores = scores(test_y, probability)
    naive_scores = scores(test_y, baseline)
    del naive_scores['log_loss']  # The baseline is a binary rule with no confidence scores.
    holdout = pd.DataFrame({'occupied': test_y, 'occupancy_probability': probability,
                            'any_reported_detection': baseline.astype(int)})
    blind_x = data.loc[~all_sites.isin(cal_sites)]

    final_models = [(columns, clone(model).fit(data.loc[y.index, columns], y))
                    for columns, model in (models[name] for name in selected)]
    artifact = {'members': final_models, 'selection': selected, 'trained_cal_sites': cal_sites.tolist(),
                'sklearn_version': sklearn.__version__}
    destination.mkdir(parents=True, exist_ok=True)
    model_path = destination / 'occupancy_model.joblib'
    joblib.dump(artifact, model_path, compress=3)
    final_prob = predict(joblib.load(model_path)['members'], blind_x)
    if not np.isfinite(final_prob).all() or not ((final_prob >= 0) & (final_prob <= 1)).all():
        raise ValueError('Invalid probabilities from saved model')
    blind = pd.DataFrame({'occupancy_probability': final_prob}, index=blind_x.index)
    blind.to_csv(destination / 'blind_predictions.csv', float_format='%.8f')
    holdout.to_csv(destination / 'cal_holdout_predictions.csv', float_format='%.8f')

    with path.open('rb') as source:
        digest = file_digest(source, 'sha256').hexdigest()
    report = {
        'dataset_sha256': digest, 'seed': SEED, 'sklearn_version': sklearn.__version__,
        'probability_task': 'Species occupancy by site and wave, estimated retrospectively',
        'development_sites': len(development_sites), 'development_rows': len(train_y),
        'holdout_sites': test_sites.tolist(), 'holdout_rows': len(test_y),
        'holdout_occupied': int(test_y.sum()), 'prevalence_only_brier': brier_score_loss(
            test_y, np.full(len(test_y), train_y.mean())),
        'selection_metric': 'four-fold CAL development Brier score grouped by site',
        'selected': winner, 'model_members': selected, 'development_cv': cv,
        'cal_holdout': test_scores, 'site_bootstrap_95pct_roc_auc': site_interval(test_y, probability),
        'cal_holdout_any_detection_baseline': naive_scores,
        'cal_holdout_by_wave': {wave: scores(part.occupied, part.occupancy_probability)
                                for wave, part in holdout.groupby('wave')},
        'final_cal_sites': len(cal_sites), 'final_cal_rows': len(y),
        'blind_sites': blind_x.index.get_level_values('site_id').nunique(),
        'blind_prediction_rows': len(blind), 'cleaning': cleaning,
    }
    (destination / 'scores.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: report[k] for k in ['cal_holdout', 'site_bootstrap_95pct_roc_auc',
                                            'cal_holdout_any_detection_baseline', 'blind_prediction_rows']},
                     indent=2), flush=True)


def predict(members, features):
    return np.mean([model.predict_proba(features[columns])[:, 1] for columns, model in members], axis=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset_zip', type=Path)
    parser.add_argument('--output', type=Path,
                        default=Path(__file__).resolve().parents[1] / 'work/ghost-population')
    parser.add_argument('--model', type=Path, help='Use a model from this script without reading reference labels')
    args = parser.parse_args()
    with threadpool_limits(limits=4):
        if args.model is None:
            train(args.dataset_zip, args.output)
        else:
            features, _, _, _ = load_data(args.dataset_zip, labels=False)
            fitted = joblib.load(args.model)
            results = pd.DataFrame({'occupancy_probability': predict(fitted['members'], features)}, index=features.index)
            args.output.mkdir(parents=True, exist_ok=True)
            results.to_csv(args.output / 'occupancy_predictions.csv', float_format='%.8f')


if __name__ == '__main__':
    main()
