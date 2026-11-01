// @ts-check
const fs = require('fs');
const path = require('path');

const TEMPLATE_PATH = path.join(__dirname, '../../src/dsa_visualizer/template.html');

/**
 * Generate a visualizer HTML file with specific trace and adaptation context.
 * @param {string} outputPath
 * @param {object} options
 */
function createMockVisualization(outputPath, options = {}) {
  const template = fs.readFileSync(TEMPLATE_PATH, 'utf-8');

  const title = JSON.stringify(options.title || "Factorial (Recursion)");
  const codeLines = options.codeLines || [
    "def factorial(n):",
    "    if n <= 1:",
    "        return 1",
    "    return n * factorial(n - 1)",
    "",
    "result = factorial(3)"
  ];
  const steps = options.steps || [
    {
      step: 1,
      line: 6,
      code: "result = factorial(3)",
      event: "call",
      animation_type: "call",
      variables: { n: 3 },
      explanation: "Initial call with n=3."
    },
    {
      step: 2,
      line: 2,
      code: "    if n <= 1:",
      event: "line",
      animation_type: "line",
      variables: { n: 3 },
      explanation: "Check base case for n=3 (false)."
    },
    {
      step: 3,
      line: 4,
      code: "    return n * factorial(n - 1)",
      event: "call",
      animation_type: "call",
      variables: { n: 2 },
      explanation: "Recursive call with n=2."
    },
    {
      step: 4,
      line: 3,
      code: "        return 1",
      event: "return",
      animation_type: "return",
      variables: { n: 1, return_value: 1 },
      explanation: "Base case reached: return 1."
    }
  ];

  const adaptation = options.adaptation || null;

  let html = template
    .replace('__TITLE__', title)
    .replace('__CODE_LINES_JSON__', JSON.stringify(codeLines))
    .replace('__TRACE_JSON__', JSON.stringify(steps))
    .replace('__OUTPUT_JSON__', JSON.stringify("result = 6"))
    .replace('__ADAPTATION_CONTEXT_JSON__', adaptation ? JSON.stringify(adaptation) : 'null');

  fs.writeFileSync(outputPath, html, 'utf-8');
  return outputPath;
}

module.exports = { createMockVisualization };
