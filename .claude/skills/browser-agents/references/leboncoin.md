# Leboncoin: reading searches

- Leboncoin, checked 2026-10-17: `--page-data` on a search page gives `props.pageProps.searchData.ads` (35 ads a page:
  `subject`, `price[0]`, `url`, `attributes` with `condition`, `location`, `first_publication_date`; `body` is empty,
  the full description is on the ad's page). About 540 KB a page: always with `--out`. Category ids: read them from
  the ads' `category_id` (15 = Ordinateurs), never guess one (task 215 tried 17: phones, 27: books). `searchData`
  also says `total` and `max_pages` (100). Logged out, every search page from 20 on gets DataDome's captcha whatever
  the IP (task 217); the read then sends the task to the logged-in profile by itself, which reads them one every
  6-11 s. To stay fast, keep each search under 20 pages: slice it by price (`&price=0-300`, `&price=300-500`…) or by
  region so a slice holds fewer than ~650 ads, and read every slice's pages in one call on the proxy.
