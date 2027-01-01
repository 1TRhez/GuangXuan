"""Deterministic burst comparison, independent of user marks and identity."""

FLAT = ('近全黑','近全白','近乎纯色')
SEVERE = FLAT + ('严重模糊',)


def _score(value):
    return type(value) in (int, float) and 0 <= value <= 100


def _native(group):
    """Never let the first frame a user inspected gain an unfair advantage."""
    if len(group) < 2:
        return None
    reviews = [(r['m'].get('insights') or {}).get('nativeReview') for r in group]
    if not all(isinstance(v, dict) and v.get('native') is True for v in reviews):
        return None
    first = reviews[0]
    for field in ('width', 'height', 'label', 'source'):
        value = first.get(field)
        if field in ('width','height'):
            if type(value) is not int or value <= 0:
                return None
        elif not isinstance(value, str) or not value.strip():
            return None
        if any(v.get(field) != value for v in reviews[1:]):
            return None
    # Compare like measurements. A missing eye score is never a zero.
    sharp = all(_score(v.get('sharp')) for v in reviews)
    eye = all(_score(v.get('eye')) for v in reviews)
    if sharp and eye:
        return [.6*v['eye'] + .4*v['sharp'] for v in reviews]
    if sharp or eye:
        return [v['eye' if eye else 'sharp'] for v in reviews]
    return None


def _area(person):
    box = person.get('box')
    if not isinstance(box, (list,tuple)) or len(box)!=4 or not all(_score(x) and x<=1 for x in box):
        return 0
    x,y,u,v = box
    return max(0,u-x)*max(0,v-y)


def _portrait(hints):
    people = hints.get('people') or []
    detected = hints.get('detected')
    total = max(len(people), detected if type(detected) is int else 0)
    opened = sum(p.get('state')=='睁眼' for p in people)
    closed = sum(p.get('state')=='疑似闭眼' for p in people)
    report = dict(open=opened, closed=closed, unknown=total-opened-closed, total=total,
                  groupPhoto=total>=2, reasons=[], usesNative=False, closeCall=False)
    reasons = report['reasons']
    if not people:
        return report, 0., 0., 0.
    first = people[0]
    main = first.get('state')
    bonus = 0.
    if main=='疑似闭眼':
        # A primary blink already carries a small penalty in technical quality.
        bonus -= 12
        reasons.append('主脸疑似闭眼')
    elif main=='睁眼':
        bonus += 3
        if total==1:
            reasons.append('主脸睁眼')
        if first.get('smile') or '微笑候选' in hints.get('flags',[]):
            bonus += 1.5
            reasons.append('主脸微笑候选')
    else:
        reasons.append('主脸眼睛待确认')
    if total>=2:
        reasons.append(f'检测到的 {total} 人均睁眼' if opened==total else f'{opened}/{total} 人睁眼')
        if closed and (main!='疑似闭眼' or closed>1):
            reasons.append(f'{closed} 人疑似闭眼')
        if report['unknown']:
            reasons.append(f"{report['unknown']} 人待确认")
    primary_area = _area(first)
    secondary = coverage = eye_sum = eye_weight = 0.
    for i, person in enumerate(people):
        area = _area(person)
        # Include all faces in the visible count, but do not give a tiny
        # bystander the same vote as a similarly sized second subject.
        weight = min(1., 2*area/primary_area) if i and primary_area and area else 1.
        state = person.get('state')
        if i:
            coverage += weight
            secondary += weight * (6 if state=='睁眼' else -7 if state=='疑似闭眼' else 0)
        pair = person.get('eyeScores')
        if state=='睁眼' and isinstance(pair,(tuple,list)) and len(pair)==2 and all(map(_score,pair)):
            # Prefer near-eye detail. A softer far eye is common at wide apertures.
            strength = .8*max(pair)+.2*min(pair)
            eye_sum += weight*(strength-50)/50
            eye_weight += weight
            if not i and strength>=70:
                reasons.append('主脸眼部细节清晰')
            elif not i and max(pair)<40:
                reasons.append('主脸眼部偏软')
    # Faces beyond the landmark cap are unverified and probably small.
    # Dilute the secondary bonus, without treating them as closed eyes.
    coverage += .25*(total-len(people))
    bonus += 3*eye_sum/max(1.,eye_weight)
    return report, bonus, secondary, coverage


def order(group):
    """Attach reports and order one non-empty burst (or singleton) in place."""
    native = _native(group)
    portraits = [_portrait(r['m'].get('insights') or {}) for r in group]
    # Common denominator: losing detections must not improve the open ratio.
    coverage = max(1., max(p[3] for p in portraits))
    ranking = []
    for i, row in enumerate(group):
        hints = row['m'].get('insights') or {}
        report, bonus, other, _ = portraits[i]
        row['moment'] = report
        reasons = report['reasons']
        # Technical quality already includes subject sharpness, eyes, clipping
        # and global context. Reserve headroom for positive portrait evidence.
        score = 5 + .80*row['quality']/.70 + bonus + other/coverage
        target = hints.get('target') or {}
        sharp = target.get('sharp')
        issues = hints.get('issues') or []
        severe = next((s for s in SEVERE if s in issues), None)
        if _score(sharp) and not severe:
            if sharp>=70:
                reasons.append('主体细节清晰')
            elif sharp<40:
                reasons.append('主体偏软')
        if row['exp']<55:
            reasons.append('明暗细节待查')
        elif row['exp']>=88 and severe not in FLAT:
            reasons.append('预览曝光较稳')
        if native is not None:
            report['usesNative'] = True
            score += .08*(native[i]-50)
            reasons.append('已比较原片细节')
        if severe:
            score -= 12
            reasons.insert(0, severe)
        elif '疑似拖影' in issues:
            reasons.append('疑似拖影，留意动态效果')
        if row['issue']:
            score -= 8
            reasons.append(row['issue'])
        if not reasons:
            reasons.append('参考预览清晰度与曝光')
        report['score'] = min(100, max(0, round(score)))
        ranking.append((-score, bool(row['issue']), -row['quality'], -row['sharp'], row['path'], i))
    group[:] = [group[key[-1]] for key in sorted(ranking)]
    if len(group)>1:
        best = group[0]['moment']
        if best['score']-group[1]['moment']['score']<=2:
            for row in group:
                report = row['moment']
                if best['score']-report['score']<=2:
                    report['closeCall'] = True
                    report['reasons'].append('同组分数接近，建议对比')
