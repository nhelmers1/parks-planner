// Match score: how well a park fits the person's preferences, 0-100.
//
// Each category slider (0-10) says how much the person likes that category in
// general; 0 means "doesn't matter". A park's fit is its 0-10 score there.
//
// If the person has set any sub-category sliders, the category is judged by
// its parts instead: each part's slider says how much that specific thing
// matters (parts left alone follow the category slider). Only the parts the
// park actually has are used: the park's fit is the average, over those parts,
// of the park's score times how much the person likes that part compared with
// their favorite part. A park with no part-by-part detail uses its overall
// category score for every part. Parts set to 0 are skipped. The category counts as much as the person's
// favorite part.
//
// Example: hoodoos 8, arches 8 (favorites), fossils 4. Bryce has hoodoos 10
// and arches 7, so its fit is (10 + 7) / 2 = 8.5. A park with only fossils 10
// gets 10 x 4/8 = 5.
//
// Match = sum(weight x fit) / sum(weight x 10), as a percent.
(function () {
  function isCustomized(cat, prefs) {
    return cat.subs.some(s => prefs.subs && prefs.subs[s.id] != null);
  }

  function subWeight(cat, sub, prefs) {
    const v = prefs.subs && prefs.subs[sub.id];
    return v != null ? v : ((prefs.cats || {})[cat.id] || 0);
  }

  function categoryFit(p, cat, prefs) {
    const main = (p.tags || {})[cat.id] || 0;
    if (!isCustomized(cat, prefs)) return { weight: (prefs.cats || {})[cat.id] || 0, fit: main };
    const parkSubs = p.subs || {};
    const hasDetail = cat.subs.some(s => parkSubs[s.id]);
    const weights = cat.subs.map(s => subWeight(cat, s, prefs));
    const wmax = Math.max(0, ...weights);
    if (!wmax) return { weight: 0, fit: 0 };
    let sum = 0, count = 0;
    cat.subs.forEach((s, i) => {
      const v = hasDetail ? (parkSubs[s.id] || 0) : main;
      if (!v || !weights[i]) return; // the park doesn't have this part, or it doesn't matter to you
      sum += v * weights[i] / wmax; count += 1;
    });
    const fit = count ? sum / count : 0;
    return { weight: wmax, fit };
  }

  function hasAny(prefs, groups) {
    return groups.some(g => g.categories.some(c => categoryFit({}, c, prefs).weight > 0));
  }

  // Returns { pct, strong: [category names], weak: [...] } or null when no preferences are set.
  function score(p, prefs, groups) {
    let num = 0, den = 0;
    const parts = [];
    groups.forEach(g => g.categories.forEach(c => {
      const { weight, fit } = categoryFit(p, c, prefs);
      if (!weight) return;
      num += weight * fit; den += weight * 10;
      parts.push({ name: c.name, weight, fit });
    }));
    if (!den) return null;
    const important = parts.filter(x => x.weight >= 5);
    return {
      pct: Math.round((num / den) * 100),
      strong: parts.filter(x => x.fit >= 7).sort((a, b) => b.weight * b.fit - a.weight * a.fit).map(x => x.name),
      weak: important.filter(x => x.fit < 3).sort((a, b) => b.weight - a.weight).map(x => x.name),
    };
  }

  window.Match = { score, hasAny, categoryFit, isCustomized, subWeight };
})();
