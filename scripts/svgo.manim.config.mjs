export default {
  multipass: true,
  floatPrecision: 2,
  plugins: [
    {
      name: "preset-default",
      params: {
        overrides: {
          removeViewBox: false,
          cleanupIds: false,
        },
      },
    },
    "convertShapeToPath",
    "collapseGroups",
    "convertTransform",
    "mergePaths",
    "removeRasterImages",
    "removeStyleElement",
    "removeScriptElement",
  ],
};
