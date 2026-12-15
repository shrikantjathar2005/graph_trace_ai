This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.

## GraphTrace Studio concept preview

The interactive studio concept (sample repository data) is included as a static page at:

- Local development: `http://localhost:3000/graphtrace-studio-concept.html`
- Source: [`public/graphtrace-studio-concept.html`](public/graphtrace-studio-concept.html)

Start the Next.js development server with `npm run dev` to open it locally. When this app is deployed, the same path is available from the deployment's base URL.

## Repository Explorer

Start the app with `npm run dev` and select **Repo Explorer** in the sidebar, or open [the local explorer](http://localhost:3000/repository-explorer/index.html). The [static entry page](public/repository-explorer/index.html) also runs directly from a checkout without a development server.

This branch hosts the explorer in `graph_trace_ai`. Its data is a pinned snapshot of [GraphTrace-AI at 6e6bba4](https://github.com/shrikantjathar2005/GraphTrace-AI/tree/6e6bba4d4c0eb04f44edd904d7f1f0afa6b2111d). The browser reads the bundled index locally. It never uploads your working tree or requests a GitHub token.

- Select **All files** to show all 144 tracked files across 33 directories. Select a file to see its links, or double-click to inspect its neighborhood.
- Use **Tree**, search, filters and the zoom controls to navigate. The inspector links to specific source lines.
- Select **Trace path** and **Find path** to follow the example from `GraphExplorer.tsx` to `queries.py`. Solid lines denote explicit structural or source evidence. Dashed lines indicate inferred relationships such as matching an HTTP request to a route. Static analysis cannot verify runtime execution.

Run the standalone regression tests with `node --test tools/repository-explorer/test.mjs`. Refresh the public index using Python 3.12 and a local checkout of the mapped backend and frontend repository.

```sh
python3 tools/repository-explorer/index_repo.py /path/to/GraphTrace-AI
```

The indexer reads Git objects at HEAD and writes `public/repository-explorer/current.js`. Check the generated data before committing and update the snapshot-specific test assertions if the source has changed. The overview layout and HTTP matching rules are specific to the mapped project.
