// Match score: how well a park fits the person's preferences, 0-100.
//
// Each category slider (0-10) says how much that category matters; 0 means
// "doesn't matter". A park's fit for a category is its 0-10 score there.
// With details turned on, the sub-category sliders decide which parts of the
// category matter most, and the strongest sub slider sets how much the whole
// category counts.
// Match = sum(weight x fit) / sum(weight x 10), as a percent.
(function () {
  // A park with a main score but no sub-category detail (common outside the
  // national parks) gets half its main score for each sub-category, so it is
  // neither ignored nor over-credited.
  const NO_DETAIL_FACTOR = 0.5;

  function categoryFit(p, cat, prefs) {
    const main = (p.tags || {})[cat.id] || 0;
    const useSubs = prefs.subsOn && prefs.subsOn[cat.id] && cat.subs.length;
    if (!useSubs) return { weight: (prefs.cats || {})[cat.id] || 0, fit: main };
    const parkSubs = p.subs || {};
    const hasDetail = cat.subs.some(s => parkSubs[s.id]);
    let wsum = 0, vsum = 0, wmax = 0;
    cat.subs.forEach(s => {
      const w = (prefs.subs || {})[s.id] || 0;
      if (!w) return;
      const v = hasDetail ? (parkSubs[s.id] || 0) : main * NO_DETAIL_FACTOR;
      wsum += w; vsum += w * v; wmax = Math.max(wmax, w);
    });
    return { weight: wmax, fit: wsum ? vsum / wsum : 0 };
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

  window.Match = { score, hasAny, categoryFit };
})();
