const { getDefaultConfig } = require('expo/metro-config');

const config = getDefaultConfig(__dirname);

// exact-app/ is the Exact version of the benchmark, with its own build output and a link to the
// Exact checkout. The React Native app imports nothing from it.
config.resolver.blockList = [/\/exact-app\/.*/];

module.exports = config;
