// Match score: how well a park fits the person's preferences, 0-100.
//
// Each category slider (0-10) says how much the person likes that category in
// general; 0 means "doesn't matter". A park's fit is its 0-10 score there.
//
// If the person has set any sub-category sliders, the park's score stays the
// park's own; only "how much you care" changes: it becomes your part settings
// averaged over the parts this park has, weighted by how big each part is
// there. Bryce Geology: park 10, made of hoodoos 10 and arches 7; you set
// hoodoos 8 and arches 8, so you care 8.
//
// The match is judged on what the park has. Each category you rated counts in
// proportion to how big it is at the park (its score) and how much you care.
// So a park's main features drive the match, and a small feature (say
// Mountains 3) only nudges it. Things the park doesn't have (below HAS_MIN)
// count only a little (MISSING_SHARE), so missing things barely lower the
// match, but a site with just one thing you like can't score 100%.
//
// For things it has:  weight = you x park,  value = park
// Match = sum(weight x value) / (sum(weight x 10) + MISSING_SHARE x sum(you x 10 x 10, for things it lacks))
(function () {
  const HAS_MIN = 3;
  const MISSING_SHARE = 0.15;

  function isCustomized(cat, prefs) {
    return cat.subs.some(s => prefs.subs && prefs.subs[s.id] != null);
  }

  function subWeight(cat, sub, prefs) {
    const v = prefs.subs && prefs.subs[sub.id];
    return v != null ? v : categoryValue(cat, prefs);
  }

  function allPartsSet(cat, prefs) {
    return cat.subs.length > 0 && cat.subs.every(s => prefs.subs && prefs.subs[s.id] != null);
  }

  // The category's own value: the slider, or the simple average of its parts
  // once every part has been set.
  function categoryValue(cat, prefs) {
    if (allPartsSet(cat, prefs)) {
      return Math.round(cat.subs.reduce((t, s) => t + prefs.subs[s.id], 0) / cat.subs.length);
    }
    return (prefs.cats || {})[cat.id] || 0;
  }

  // Returns { fit: the park's own score for the category, weight: how much you
  // care about what this park has there, custom }.
  // For a category where you've set parts, "how much you care" is your part
  // settings averaged over the parts this park has, weighted by how big each
  // part is at this park. A park with no part detail uses the average of your parts.
  function categoryFit(p, cat, prefs) {
    const main = (p.tags || {})[cat.id] || 0;
    if (!isCustomized(cat, prefs)) return { weight: categoryValue(cat, prefs), fit: main, custom: false };
    const parkSubs = p.subs || {};
    let num = 0, den = 0;
    cat.subs.forEach(s => {
      const v = parkSubs[s.id] || 0;
      num += v * subWeight(cat, s, prefs); den += v;
    });
    const weight = den ? num / den
      : cat.subs.reduce((t, s) => t + subWeight(cat, s, prefs), 0) / cat.subs.length;
    return { weight, fit: main, custom: true };
  }

  function hasAny(prefs, groups) {
    return Object.values(prefs.cats || {}).some(v => v > 0) || Object.values(prefs.subs || {}).some(v => v > 0);
  }

  // Returns { pct, strong, weak, parts, topN } or null when no preferences are set.
  // parts: [{ name, weight, fit, custom, value, points, counted }], best first.
  // value = fit x weight / your top weight (0-10); points = what it adds to the match.
  function score(p, prefs, groups) {
    const parts = [];
    groups.forEach(g => g.categories.forEach(c => {
      const { weight, fit, custom } = categoryFit(p, c, prefs);
      if (weight) parts.push({ name: c.name, weight, fit, custom, has: fit >= HAS_MIN });
    }));
    if (!parts.length) return null;
    let num = 0, den = 0;
    parts.forEach(x => {
      if (x.has) { num += x.weight * x.fit * x.fit; den += x.weight * x.fit * 10; }
      else den += MISSING_SHARE * x.weight * 100;
    });
    const pct = (num / den) * 100;
    // points: how much each category adds to the match (they add up to it).
    parts.forEach(x => { x.points = x.has ? (x.weight * x.fit * x.fit / den) * 100 : 0; });
    parts.sort((a, b) => b.fit - a.fit || b.weight - a.weight);
    return {
      pct: Math.round(pct),
      strong: parts.filter(x => x.weight >= 5 && x.fit >= 7).map(x => x.name),
      weak: parts.filter(x => !x.has && x.weight >= 5).sort((a, b) => b.weight - a.weight).map(x => x.name),
      parts,
    };
  }

  window.Match = { score, hasAny, categoryFit, isCustomized, subWeight, allPartsSet, categoryValue };
})();
