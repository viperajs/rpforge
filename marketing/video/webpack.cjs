// The bundler settings shared by remotion.config.ts (the CLI and studio) and
// scripts/render.mjs (the API): the video imports the site's own stylesheet
// (frontend-react/src/index.css) and a few of its components, so CSS goes
// through the site's PostCSS setup (Tailwind + autoprefixer, nothing else),
// and code outside this folder resolves its packages from here.
const fs = require('node:fs');
const path = require('node:path');

const here = __dirname;

// REMOTION_BROWSER, else the headless shell this repository's cloud sessions
// have, else null: Remotion downloads its own.
const preinstalled = '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell';
const browserExecutable = process.env.REMOTION_BROWSER ?? (fs.existsSync(preinstalled) ? preinstalled : null);

function webpackOverride(config) {
  return {
    ...config,
    resolve: {
      ...config.resolve,
      modules: [path.join(here, 'node_modules'), 'node_modules'],
      alias: {
        ...(config.resolve?.alias ?? {}),
        react: path.join(here, 'node_modules/react'),
        'react-dom': path.join(here, 'node_modules/react-dom'),
        'highlight.js': path.join(here, 'node_modules/highlight.js'),
      },
    },
    module: {
      ...config.module,
      rules: [
        ...(config.module?.rules ?? []).filter(
          (rule) => !(rule && rule !== '...' && typeof rule === 'object' && rule.test?.toString().includes('.css')),
        ),
        {
          test: /\.css$/i,
          use: [
            require.resolve('style-loader'),
            { loader: require.resolve('css-loader'), options: { importLoaders: 1 } },
            {
              loader: require.resolve('postcss-loader'),
              options: {
                postcssOptions: {
                  plugins: [
                    [require.resolve('tailwindcss'), { config: path.join(here, 'tailwind.config.ts') }],
                    require.resolve('autoprefixer'),
                  ],
                },
              },
            },
          ],
        },
      ],
    },
  };
}

module.exports = { webpackOverride, browserExecutable };
