// 0.44.0 (Stage 3): hour grids. The code lives in runner.cjs, because the driver travels to the home machines as one file whose
// hash must equal the server's. This file only gives it a name of its own for the tests (grid.test.cjs).
module.exports = require('./runner.cjs').GRID;
