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
// Missing things don't cost points. The match is the average of the park's
// best TOP_N categories (or fewer, if you rated fewer), each counted as the
// park's score there times how much you care compared with your favorite
// category. So a park only needs to be great at a handful of the things you
// like; lacking the rest doesn't pull it down.
//
// Example: you rate Mountains 10, Hiking 10, Lakes 5, Canyons 8 and more.
// A park with Mountains 10, Hiking 9, Lakes 10 (x 5/10 = 5), Waterfalls 8 (rated
// 8: x 0.8 = 6.4) and Forests 8 (rated 7: 5.6) scores (10+9+6.4+5.6+5)/5 = 72%.
(function () {
  const STRENGTH_BOOST = 4; // used when averaging the parts inside a category
  const TOP_N = 5;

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
      if (weight) parts.push({ name: c.name, weight, fit, custom });
    }));
    if (!parts.length) return null;
    const wTop = Math.max(...parts.map(x => x.weight));
    parts.forEach(x => { x.value = x.fit * x.weight / wTop; });
    parts.sort((a, b) => b.value - a.value || b.weight - a.weight);
    const n = Math.min(TOP_N, parts.length);
    parts.forEach((x, i) => { x.counted = i < n; x.points = x.counted ? (x.value / n) * 10 : 0; });
    const pct = parts.reduce((t, x) => t + x.points, 0);
    return {
      pct: Math.round(pct),
      topN: n,
      strong: parts.filter(x => x.fit >= 7).sort((a, b) => b.value - a.value).map(x => x.name),
      weak: parts.filter(x => x.weight >= 5 && x.fit < 3).sort((a, b) => b.weight - a.weight).map(x => x.name),
      parts,
    };
  }

  window.Match = { score, hasAny, categoryFit, isCustomized, subWeight, allPartsSet, categoryValue };
})();
