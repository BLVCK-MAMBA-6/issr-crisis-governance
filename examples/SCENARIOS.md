# Synthetic scenario construction

All runs end at **2026-08-21 00:00 UTC**. Counts, scores, texts and author tokens are invented. They describe no real event in Alabama.

Every county has fourteen pre-window history days, each with 16 distinct synthetic authors and two high-distress votes. Normal current windows have 12 six-hour buckets with four authors each and one high-distress vote in alternating buckets. This yields 48 authors and six high votes per normal 72-hour window.

Elevated counties have six authors per bucket: four high votes in each of the first eight buckets and five in each of the last four. This yields 72 authors and 52 high votes, increased author volume and recent acceleration. A post's synthetic raw binary logit is twice logit(0.9) or twice logit(0.1); lexical scores are 0.88/0.12. These are supplied scenario inputs, not predictions from a language model.

- `genuine_local_cluster`: Jefferson, St. Clair and Shelby receive the elevated pattern. Their pairwise adjacency is in the frozen Census graph.
- `rural_small_sample_noise`: Wilcox has six authors, four high and two low, rather than a normal current window. Its history and the rest of the state remain available. This tests shrinkage without pretending shrinkage repairs missing coverage.
- `statewide_news_shock`: the first 44 Alabama FIPS codes receive the elevated pattern. The remaining 23 counties stay normal. The scenario name supplies a simulated cause, but the engine only observes shared elevation and labels its cause unverified.
- `coordinated_template_burst`: normal Jefferson evidence plus one token submitting 50 posts in 50 minutes. Five different copy-paste templates are repeated ten times each. Deduplication removes 45; burst contribution capping removes four of the five survivors. The one remaining high vote cannot inflate the distinct-author denominator fifty times.

The generator is `src/scenarios.py`. Distinct context tokens prevent normal synthetic rows from accidentally forming one repetitive template; this is not a natural-language accuracy benchmark. No target-state lookup is used in production routing. `examples/reference_run/` contains the actual aggregate output of the recorded run, not manually labeled clinical ground truth.

`calibration.json` is a separate artificial 700-outcome grid with an optimum temperature approximately 2.0. `policy.json` declares all decision thresholds. Neither artifact establishes performance on a real population.
