# BEYOND THE NOISE: daily-updating version

`index.html` is the app. A GitHub Action researches new legislation and news every day, writes
`data/news.json` and `data/records.json`, and opens a pull request. You review it and merge it,
and the live site updates. Nothing reaches voters until you merge.

## Set up (about 15 minutes)
1. Create a new GitHub repository and upload everything in this folder, including the hidden `.github` folder.
2. Settings > Secrets and variables > Actions > New repository secret. Name `ANTHROPIC_API_KEY`, value is your key from console.anthropic.com.
3. Settings > Actions > General > Workflow permissions: choose "Read and write permissions" and tick
   "Allow GitHub Actions to create and approve pull requests".
4. Settings > Pages > Build from a branch > `main` / root. Your site address appears there.
5. Actions tab > "Update news and records" > Run workflow (choose `news`) to test it once.
6. Open the pull request it creates, check the items and their source links, merge. Done.

## When it runs
- News: every day (19:00 UTC, about 6am Sydney). Records: every Sunday. Change the times in `.github/workflows/update.yml`.

## What the job guarantees, and what it does not
- Kept: only items with an https link that appeared in the search results, a real date within 45 days, and allowed party, issue and type labels.
- Not guaranteed: that a source was read correctly. Skim every pull request.
- It never changes quiz questions or party match scores. If something big changes (a party reverses a policy, a law the questions describe changes), update those by hand.
- Cost: each run makes several web-search calls (set `MAX_SEARCHES` to limit them). Watch usage in the Anthropic console.

## Not in this version
- The "AI deeper read" and shared Insights need Claude's hosted runtime and show as unavailable here.
- This has not been run against the live API from where it was written, so expect to fix small things on the first run.
