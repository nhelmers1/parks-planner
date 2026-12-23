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
// The match asks: how good are the best things this park has, for you?
// For each thing the park has, "for you" = park score x your score / 10
// (so Mountains 10 that you rate 10 is a 10; Snow 10 that you rate 5 is a 5).
// Those are ranked best first and averaged, with each one counting a bit less
// than the one before it (DECAY): the best counts fully, the 2nd counts 60%,
// the 3rd 36%, and so on. Your favorite things at a park drive the match;
// middling extras barely move it; missing things don't count at all. Any
// park can reach 100% if what it has best is what you love most.
//
// Example: a park with Mountains 10, Hiking 9, Snow 8. You: Mountains 10,
// Hiking 10, Snow 5. For you: 10, 9, 4. Match = (10x1 + 9x0.6 + 4x0.36) /
// (1 + 0.6 + 0.36) = 16.84 / 1.96 = 8.6.
//
// Finally that 0-10 value is put on a grade-like curve:
// match = 100 x (1 - (1 - value/10)^CURVE). Calibrated with Nick's picks:
// Capitol Reef (7.8 -> 93), Grand Teton (8.1 -> 94), Cedar Breaks (5.6 -> 75).
// The example above: 8.6 -> 96%.
(function () {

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
    const v = (prefs.cats || {})[cat.id];
    return v != null ? v : (prefs.base || 0);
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
    return (prefs.base || 0) > 0 || Object.values(prefs.cats || {}).some(v => v > 0) || Object.values(prefs.subs || {}).some(v => v > 0);
  }

  // Returns { pct, strong, weak, parts, topN } or null when no preferences are set.
  // parts: [{ name, weight, fit, custom, value, points, counted }], best first.
  // value = fit x weight / your top weight (0-10); points = what it adds to the match.
  const DECAY = 0.6;
  const CURVE = 1.7;

  function score(p, prefs, groups) {
    if (!hasAny(prefs, groups)) return null;
    const parts = [];
    groups.forEach(g => g.categories.forEach(c => {
      const { weight, fit, custom } = categoryFit(p, c, prefs);
      if (fit > 0) parts.push({ name: c.name, weight, fit, custom, forYou: fit * weight / 10 });
    }));
    if (!parts.length) return { pct: 0, size: 0, strong: [], weak: [], parts };
    // Rank by how good each thing is for you, best first, and weight them down the list.
    const ranked = [...parts].sort((a, b) => b.forYou - a.forYou);
    let wsum = 0;
    ranked.forEach((x, i) => { x.rankWeight = Math.pow(DECAY, i); wsum += x.rankWeight; });
    parts.forEach(x => { x.points = (x.forYou * x.rankWeight / wsum) * 10; });
    const raw = parts.reduce((t, x) => t + x.points, 0); // 0-100
    // Grade curve: so 90+ means you'd really enjoy it, 80s good, 70s a quick stop.
    const pct = 100 * (1 - Math.pow(1 - raw / 100, CURVE));
    if (raw > 0) parts.forEach(x => { x.points *= pct / raw; });
    parts.sort((a, b) => b.fit - a.fit || b.weight - a.weight);
    return {
      pct: Math.round(pct),
      size: parts.reduce((t, x) => t + x.forYou, 0),
      strong: ranked.filter(x => x.forYou >= 7).map(x => x.name),
      weak: [],
      parts,
    };
  }

  window.Match = { score, hasAny, categoryFit, isCustomized, subWeight, allPartsSet, categoryValue };
})();
