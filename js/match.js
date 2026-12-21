// Match score: how well a park fits the person's preferences, 0-100.
//
// Each category slider (0-10) says how much the person likes that category in
// general; 0 means "doesn't matter". A park's fit is its 0-10 score there.
//
// If the person has set any sub-category sliders, the category is judged by
// its parts instead: each part's slider says how much that specific thing
// matters (parts left alone follow the category slider; parts set to 0 are
// skipped). Only the parts the park actually has are used. Each part counts as
// the park's score times how much the person likes it compared with their
// favorite part. A park with no part-by-part detail uses its overall category
// score for every part. The category counts as much as the person's favorite
// part, or, once every part is set, as much as the simple average of the parts
// (which is also what the category slider then shows).
//
// The match is judged on what the park has. Every category you rated counts.
// If the park has it (a score of HAS_MIN or more), it counts fully: the
// park's score, weighted by how much you care. If the park doesn't have it,
// it only counts a little (MISSING_SHARE of its normal weight), so missing
// things barely lower the match, but a site with just one thing you like
// can't score 100%.
//
// Match = sum(care x score, for things it has)
//       / (sum(care x 10, for things it has) + MISSING_SHARE x sum(care x 10, for things it lacks))
(function () {
  const STRENGTH_BOOST = 4; // used when averaging the parts inside a category
  const HAS_MIN = 3;
  const MISSING_SHARE = 0.15;

  function isCustomized(cat, prefs) {
    return cat.subs.some(s => prefs.subs && prefs.subs[s.id] != null);
  }

  function subWeight(cat, sub, prefs) {
    const v = prefs.subs && prefs.subs[sub.id];
    return v != null ? v : categoryValue(cat, prefs);
  }

  // Average of values (0-10) with importance weights, leaning toward the high values.
  function leaningAverage(items) {
    let num = 0, den = 0;
    items.forEach(({ value, weight }) => {
      const w = weight * (STRENGTH_BOOST + value);
      num += w * value; den += w;
    });
    return den ? num / den : 0;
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

  function categoryFit(p, cat, prefs) {
    const main = (p.tags || {})[cat.id] || 0;
    if (!isCustomized(cat, prefs)) return { weight: (prefs.cats || {})[cat.id] || 0, fit: main, custom: false };
    const parkSubs = p.subs || {};
    const hasDetail = cat.subs.some(s => parkSubs[s.id]);
    const weights = cat.subs.map(s => subWeight(cat, s, prefs));
    const wmax = Math.max(0, ...weights);
    if (!wmax) return { weight: 0, fit: 0, custom: true };
    const items = [];
    cat.subs.forEach((s, i) => {
      const v = hasDetail ? (parkSubs[s.id] || 0) : main;
      if (!v || !weights[i]) return; // the park doesn't have this part, or it doesn't matter to you
      items.push({ value: v * weights[i] / wmax, weight: 1 });
    });
    // With every part set, the category counts as much as the average of its parts;
    // otherwise as much as your favorite part.
    const weight = allPartsSet(cat, prefs) ? categoryValue(cat, prefs) : wmax;
    return { weight, fit: leaningAverage(items), custom: true };
  }

  function hasAny(prefs, groups) {
    return groups.some(g => g.categories.some(c => categoryFit({}, c, prefs).weight > 0));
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
      if (x.has) { num += x.weight * x.fit; den += x.weight * 10; }
      else den += MISSING_SHARE * x.weight * 10;
    });
    // points: how much each category adds to the match; for missing ones, roughly what they cost.
    const pct = (num / den) * 100;
    parts.forEach(x => {
      x.points = x.has ? (x.weight * x.fit / den) * 100 : -(MISSING_SHARE * x.weight * 10 / den) * pct;
    });
    parts.sort((a, b) => b.points - a.points);
    return {
      pct: Math.round(pct),
      strong: parts.filter(x => x.weight >= 5 && x.fit >= 7).map(x => x.name),
      weak: parts.filter(x => !x.has && x.weight >= 5).sort((a, b) => b.weight - a.weight).map(x => x.name),
      parts,
    };
  }

  window.Match = { score, hasAny, categoryFit, isCustomized, subWeight, allPartsSet, categoryValue };
})();
