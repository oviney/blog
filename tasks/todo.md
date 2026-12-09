# TODO

**Cycle:** render the article kicker verbatim. Spec: [`SPEC.md`](../SPEC.md) · Plan: [`plan.md`](plan.md)

Previous cycle archived under
[tasks/archive/2026-08-29-product-boundary/](archive/2026-08-29-product-boundary/).

- [x] **T0** — cherry-pick `ddc5255` onto `origin/main` (01580a4): clean, 3 files.
- [x] **T1** — contract spec red without fix, green with it. Built both ways (`jekyll build
      --config _config.yml,_config_dev.yml`), served statically, spec run against each:
      `origin/main` layout fails on exactly the three known defects ("Platform engineering's
      adoption trap", "What Code Coverage Misses", review kicker "Trust in a signal"); fixed
      layout 2/2 passed.
- [x] **T2** — no regressions, all against the fixed working tree on 2026-12-09:
      default Playwright 426 passed / 0 failed; `test:contract` 37 passed (1 skipped);
      `test:visual:snap` 30 passed; `test:a11y` 0 errors; `test:lighthouse` exit 0 (local perf
      warnings only); `jekyll build` clean; `validate-posts.sh --all` PASSED.
- [ ] **T3** — review.
- [ ] **T4** — push + PR.
- [ ] **T5** — CI green.
- [ ] **T6** — merge, verify live.
