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
// The match asks: of everything this park has, how much do you love it?
// Each thing the park has gets a share of the park based on how big it is
// there (its score out of the total of all its scores). The match is those
// shares times how much you care (out of 10). Things the park doesn't have
// don't count at all, so any park, big or small, can reach 100% if you love
// everything it offers.
//
// Match = sum(park x you) / sum(park x 10), over everything the park has.
//
// Example: a park with Geology 9 and Hiking 6 (total 15). You: Geology 8,
// Hiking 10. Match = (9x8 + 6x10) / (15x10) = 132 / 150 = 88%.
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
    if (!hasAny(prefs, groups)) return null;
    const parts = [];
    groups.forEach(g => g.categories.forEach(c => {
      const { weight, fit, custom } = categoryFit(p, c, prefs);
      if (fit > 0) parts.push({ name: c.name, weight, fit, custom });
    }));
    const den = parts.reduce((t, x) => t + x.fit * 10, 0);
    if (!den) return { pct: 0, size: 0, strong: [], weak: [], parts };
    parts.forEach(x => { x.points = (x.fit * x.weight / den) * 100; });
    const pct = parts.reduce((t, x) => t + x.points, 0);
    parts.sort((a, b) => b.fit - a.fit || b.weight - a.weight);
    return {
      pct: Math.round(pct),
      size: den, // how much the park has overall; used to break ties
      strong: parts.filter(x => x.weight >= 5 && x.fit >= 7).map(x => x.name),
      weak: parts.filter(x => x.fit >= 5 && x.weight <= 2).map(x => x.name),
      parts,
    };
  }

  window.Match = { score, hasAny, categoryFit, isCustomized, subWeight, allPartsSet, categoryValue };
})();
