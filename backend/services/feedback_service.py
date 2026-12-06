import hashlib
import hmac
import json
from collections import Counter
from datetime import timedelta
from flask import current_app
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from .. import db
from ..errors import AppError
from ..models import Feedback, User, utcnow_naive
from ..validators import parse_rating, sanitize_text
from .notification_service import create_notification

RATING_CRITERIA = (
    {
        'key': 'ease_of_use_rating',
        'label': 'Ease of Use',
        'description': 'How easy is Planova to navigate and use?',
    },
    {
        'key': 'features_rating',
        'label': 'Features',
        'description': 'How useful and effective are the features provided by Planova?',
    },
    {
        'key': 'performance_rating',
        'label': 'Performance',
        'description': 'How fast, smooth and reliable is the application?',
    },
)

LIKED_FEATURE_OPTIONS = (
    "Dashboard & Today's Focus",
    'Priority System (P1–P4)',
    'Task Filtering & Smart Sorting',
    'Calendar & Deadline Sync',
    'Clean Interface & Navigation',
    'Other',
)

IMPROVEMENT_AREA_OPTIONS = (
    'Notifications & Reminders',
    'Mobile Experience',
    'Calendar Features',
    'Task Organization & Subtasks',
    'Speed & Performance',
    'Other',
)

RECOMMENDATION_OPTIONS = ('Yes', 'Maybe', 'No')
MAX_SUGGESTION_LENGTH = 2000
MAX_OTHER_LENGTH = 200
DUPLICATE_COOLDOWN_SECONDS = 60


def _compute_dedupe_fingerprint(user_id: int) -> str:
    """Derive a keyed HMAC-SHA256 fingerprint for duplicate prevention without exposing identity."""
    secret = (current_app.config.get('SECRET_KEY') or 'planova-default').encode('utf-8')
    return hmac.new(secret, f'feedback-user:{user_id}'.encode('utf-8'), hashlib.sha256).hexdigest()


def _parse_multi_select(raw_value, field_name: str) -> list[str]:
    if raw_value is None:
        return []
    if not isinstance(raw_value, list):
        raise AppError(f'{field_name} must be a list of selected options', 400)
    if len(raw_value) > 20:
        raise AppError(f'{field_name} contains too many selections', 400)
    cleaned = []
    seen = set()
    for item in raw_value:
        val = sanitize_text(item, max_length=100, allow_newlines=False)
        if val and val.lower() not in seen:
            seen.add(val.lower())
            cleaned.append(val)
    return cleaned


def _safe_json_list(raw_text: str | None) -> list[str]:
    if not raw_text:
        return []
    try:
        parsed = json.loads(raw_text)
        return [str(x) for x in parsed if str(x).strip()] if isinstance(parsed, list) else []
    except (ValueError, TypeError):
        return []


def get_feedback_options() -> dict:
    return {
        'overall_label': 'Overall Experience',
        'criteria': list(RATING_CRITERIA),
        'liked_features': list(LIKED_FEATURE_OPTIONS),
        'improvement_areas': list(IMPROVEMENT_AREA_OPTIONS),
        'recommendations': list(RECOMMENDATION_OPTIONS),
        'max_suggestion_length': MAX_SUGGESTION_LENGTH,
        'max_other_length': MAX_OTHER_LENGTH,
    }


def submit_feedback(user_id: int, data: dict) -> dict:
    """Validate, deduplicate, and persist a feedback submission."""
    if not isinstance(data, dict):
        raise AppError('Invalid feedback payload', 400)

    overall_rating = parse_rating(data.get('overall_rating'), 'Overall Experience')
    ease_of_use_rating = parse_rating(data.get('ease_of_use_rating'), 'Ease of Use')
    features_rating = parse_rating(data.get('features_rating'), 'Features')
    performance_rating = parse_rating(data.get('performance_rating'), 'Performance')

    recommendation = sanitize_text(data.get('recommendation'), max_length=10, allow_newlines=False)
    if recommendation not in RECOMMENDATION_OPTIONS:
        raise AppError('Would you recommend Planova must be Yes, Maybe, or No', 400)

    liked_features = _parse_multi_select(data.get('liked_features'), 'liked_features')
    improvement_areas = _parse_multi_select(data.get('improvement_areas'), 'improvement_areas')

    liked_other = sanitize_text(data.get('liked_other'), max_length=MAX_OTHER_LENGTH, allow_newlines=False) or None
    improvement_other = sanitize_text(data.get('improvement_other'), max_length=MAX_OTHER_LENGTH, allow_newlines=False) or None
    suggestions = sanitize_text(data.get('suggestions'), max_length=MAX_SUGGESTION_LENGTH, allow_newlines=True) or None

    is_anonymous = bool(data.get('is_anonymous', False))
    idempotency_key = sanitize_text(data.get('idempotency_key'), max_length=64, allow_newlines=False) or None

    fingerprint = _compute_dedupe_fingerprint(user_id)

    # 1. Explicit idempotency key check
    if idempotency_key:
        if Feedback.query.filter_by(idempotency_key=idempotency_key).first():
            raise AppError('Duplicate feedback submission detected', 409)

    # 2. Accidental rapid repeat submission prevention (same user fingerprint within cooldown with matching payload)
    cooldown_cutoff = utcnow_naive() - timedelta(seconds=DUPLICATE_COOLDOWN_SECONDS)
    recent_entries = (
        Feedback.query.filter(
            Feedback.dedupe_fingerprint == fingerprint,
            Feedback.created_at >= cooldown_cutoff,
        )
        .all()
    )
    liked_json = json.dumps(liked_features)
    improvement_json = json.dumps(improvement_areas)
    for prev in recent_entries:
        if (
            prev.overall_rating == overall_rating
            and prev.ease_of_use_rating == ease_of_use_rating
            and prev.features_rating == features_rating
            and prev.performance_rating == performance_rating
            and prev.recommendation == recommendation
            and (prev.suggestions or None) == suggestions
            and prev.liked_features == liked_json
            and prev.improvement_areas == improvement_json
        ):
            raise AppError(
                'Duplicate feedback submission detected. Please wait before submitting the same feedback again.',
                409,
            )

    entry = Feedback(
        user_id=None if is_anonymous else user_id,
        dedupe_fingerprint=fingerprint,
        idempotency_key=idempotency_key,
        is_anonymous=is_anonymous,
        overall_rating=overall_rating,
        ease_of_use_rating=ease_of_use_rating,
        features_rating=features_rating,
        performance_rating=performance_rating,
        liked_features=liked_json,
        liked_other=liked_other,
        improvement_areas=improvement_json,
        improvement_other=improvement_other,
        suggestions=suggestions,
        recommendation=recommendation,
    )

    try:
        db.session.add(entry)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise AppError('Duplicate feedback submission detected', 409)

    # Send a private confirmation notification to the submitting user (only for non-anonymous to keep strict separation)
    if not is_anonymous:
        create_notification(
            user_id=user_id,
            title='Feedback Received',
            description='Thank you for rating Planova and sharing your suggestions.',
            category='feedback',
            link='/feedback',
            dedupe_key=f'feedback-ack-{entry.id}',
        )

    return {
        'id': entry.id,
        'is_anonymous': entry.is_anonymous,
        'overall_rating': entry.overall_rating,
        'ease_of_use_rating': entry.ease_of_use_rating,
        'features_rating': entry.features_rating,
        'performance_rating': entry.performance_rating,
        'liked_features': liked_features,
        'liked_other': entry.liked_other,
        'improvement_areas': improvement_areas,
        'improvement_other': entry.improvement_other,
        'suggestions': entry.suggestions,
        'recommendation': entry.recommendation,
        'created_at': entry.created_at.isoformat(),
    }


def _valid_feedback_filter():
    """Defense-in-depth filter ensuring analytics only include valid 1-5 star submissions."""
    return (
        Feedback.overall_rating.between(1, 5),
        Feedback.ease_of_use_rating.between(1, 5),
        Feedback.features_rating.between(1, 5),
        Feedback.performance_rating.between(1, 5),
        Feedback.recommendation.in_(RECOMMENDATION_OPTIONS),
    )


def _trend_bucket(dt, granularity: str) -> str:
    if granularity == 'month':
        return dt.strftime('%Y-%m')
    if granularity == 'week':
        iso_year, iso_week, _ = dt.isocalendar()
        return f'{iso_year}-W{iso_week:02d}'
    return dt.strftime('%Y-%m-%d')


def get_admin_analytics(granularity: str = 'day', page: int = 1, per_page: int = 10) -> dict:
    """Calculate all admin feedback analytics dynamically from database records."""
    gran = granularity if granularity in ('day', 'week', 'month') else 'day'
    page = max(1, int(page))
    per_page = max(1, min(int(per_page), 50))

    validity_filters = _valid_feedback_filter()

    # 1-5. Aggregate averages and total count in SQL
    agg = db.session.query(
        func.count(Feedback.id),
        func.avg(Feedback.overall_rating),
        func.avg(Feedback.ease_of_use_rating),
        func.avg(Feedback.features_rating),
        func.avg(Feedback.performance_rating),
    ).filter(*validity_filters).one()

    total_responses = int(agg[0] or 0)
    summary = {
        'total_responses': total_responses,
        'overall_avg': round(float(agg[1]), 2) if agg[1] is not None else 0.0,
        'ease_of_use_avg': round(float(agg[2]), 2) if agg[2] is not None else 0.0,
        'features_avg': round(float(agg[3]), 2) if agg[3] is not None else 0.0,
        'performance_avg': round(float(agg[4]), 2) if agg[4] is not None else 0.0,
    }

    # 6. Star rating distribution (1..5) in SQL
    dist_rows = (
        db.session.query(Feedback.overall_rating, func.count(Feedback.id))
        .filter(*validity_filters)
        .group_by(Feedback.overall_rating)
        .all()
    )
    star_distribution = {str(star): 0 for star in range(1, 6)}
    for rating_val, cnt in dist_rows:
        if 1 <= int(rating_val) <= 5:
            star_distribution[str(int(rating_val))] = int(cnt)

    # Recommendation breakdown
    rec_rows = (
        db.session.query(Feedback.recommendation, func.count(Feedback.id))
        .filter(*validity_filters)
        .group_by(Feedback.recommendation)
        .all()
    )
    recommendation_distribution = {opt: 0 for opt in RECOMMENDATION_OPTIONS}
    for rec_val, cnt in rec_rows:
        if rec_val in recommendation_distribution:
            recommendation_distribution[rec_val] = int(cnt)

    # 7, 8, 10. Multi-select counts and time trends (selecting only needed columns)
    analytics_rows = (
        db.session.query(
            Feedback.liked_features,
            Feedback.improvement_areas,
            Feedback.overall_rating,
            Feedback.created_at,
        )
        .filter(*validity_filters)
        .order_by(Feedback.created_at.asc())
        .all()
    )

    liked_counter = Counter()
    improvement_counter = Counter()
    trend_buckets: dict[str, dict] = {}

    for liked_raw, imp_raw, overall_val, created_at in analytics_rows:
        for feat in _safe_json_list(liked_raw):
            liked_counter[feat] += 1
        for imp in _safe_json_list(imp_raw):
            improvement_counter[imp] += 1
        if created_at:
            bucket = _trend_bucket(created_at, gran)
            if bucket not in trend_buckets:
                trend_buckets[bucket] = {'count': 0, 'rating_sum': 0}
            trend_buckets[bucket]['count'] += 1
            trend_buckets[bucket]['rating_sum'] += int(overall_val)

    most_appreciated_features = [
        {'label': label, 'count': count}
        for label, count in liked_counter.most_common(10)
    ]
    most_requested_improvements = [
        {'label': label, 'count': count}
        for label, count in improvement_counter.most_common(10)
    ]

    sorted_buckets = sorted(trend_buckets.keys())
    trends = {
        'granularity': gran,
        'labels': sorted_buckets,
        'counts': [trend_buckets[b]['count'] for b in sorted_buckets],
        'average_ratings': [
            round(trend_buckets[b]['rating_sum'] / trend_buckets[b]['count'], 2)
            for b in sorted_buckets
        ],
    }

    # 9. Recent user comments (paginated, strict anonymity enforcement)
    base_recent = (
        db.session.query(Feedback, User.full_name, User.username)
        .outerjoin(User, Feedback.user_id == User.id)
        .filter(*validity_filters)
        .order_by(Feedback.created_at.desc(), Feedback.id.desc())
    )
    total_pages = max(1, (total_responses + per_page - 1) // per_page) if total_responses else 1
    page = min(page, total_pages)
    recent_rows = base_recent.offset((page - 1) * per_page).limit(per_page).all()

    recent_feedback = []
    for fb, full_name, username in recent_rows:
        # Strict anonymity: never expose user_id, name, username, or email for anonymous submissions
        author_label = 'Anonymous' if fb.is_anonymous else (full_name or username or 'User')
        recent_feedback.append({
            'id': fb.id,
            'author': author_label,
            'is_anonymous': bool(fb.is_anonymous),
            'overall_rating': fb.overall_rating,
            'ease_of_use_rating': fb.ease_of_use_rating,
            'features_rating': fb.features_rating,
            'performance_rating': fb.performance_rating,
            'liked_features': _safe_json_list(fb.liked_features),
            'liked_other': fb.liked_other,
            'improvement_areas': _safe_json_list(fb.improvement_areas),
            'improvement_other': fb.improvement_other,
            'suggestions': fb.suggestions or '',
            'recommendation': fb.recommendation,
            'created_at': fb.created_at.isoformat() if fb.created_at else None,
        })

    return {
        'summary': summary,
        'star_distribution': star_distribution,
        'recommendation_distribution': recommendation_distribution,
        'most_appreciated_features': most_appreciated_features,
        'most_requested_improvements': most_requested_improvements,
        'trends': trends,
        'recent_feedback': recent_feedback,
        'pagination': {
            'page': page,
            'per_page': per_page,
            'total_items': total_responses,
            'total_pages': total_pages,
        },
    }
