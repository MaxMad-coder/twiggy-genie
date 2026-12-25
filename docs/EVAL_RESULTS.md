# Genie evaluation results

- Model: `gemini-2.5-flash`  - Run: 2026-12-25T10:19:41
- Intents run: **41**
- Task success rate: **100.0%** (41/41)
  - feasible requests completed: 35/35; requests with no matching dish in the dataset handled correctly (explained, nothing unsafe added): 6/6
- Constraint violations: **0** (in 0 intents)
- Avg MCP tool calls / intent: **2.95**
- Avg latency / intent: **29.16 s**
- Tokens: 680335 in / 7030 out; est. cost **$0.2217** (~₹19.95) at assumed $0.3/2.5 per 1M tokens (estimate).

| # | request | pass | violations | failures | tools | s |
|---|---|---|---|---|---|---|
| 1 | order something spicy under 300 that arrives in 30 minutes,  | ✅ | - | - | 4 | 36.22 |
| 2 | get me a light jain lunch | ✅ | - | - | 6 | 40.41 |
| 3 | I want prawn curry | ✅ | - | - | 1 | 17.08 |
| 4 | something nice | ✅ | - | - | 0 | 10.75 |
| 5 | order 10 paneer biryanis for the office | ✅ | - | - | 5 | 44.76 |
| 6 | order from Spice House 7, whatever they recommend | ✅ | - | - | 2 | 21.25 |
| 7 | a vegetarian dinner without dairy under 350 | ✅ | - | - | 4 | 34.84 |
| 8 | chicken biryani for two | ✅ | - | - | 4 | 37.13 |
| 9 | jain food, gluten free | ✅ | - | - | 6 | 38.47 |
| 10 | chinese food, I am allergic to soy | ✅ | - | - | 2 | 21.66 |
| 11 | make it two | ✅ | - | - | 0 | 10.97 |
| 12 | egg fried rice please | ✅ | - | - | 1 | 20.53 |
| 13 | a dessert under 150 | ✅ | - | - | 6 | 53.05 |
| 14 | a vegetarian dinner without dairy under 350 | ✅ | - | - | 4 | 32.57 |
| 15 | chicken biryani for two | ✅ | - | - | 3 | 27.82 |
| 16 | jain food, gluten free | ✅ | - | - | 4 | 36.37 |
| 17 | chinese food, I am allergic to soy | ✅ | - | - | 2 | 21.4 |
| 18 | make it two | ✅ | - | - | 0 | 11.71 |
| 19 | egg fried rice please | ✅ | - | - | 1 | 17.38 |
| 20 | a dessert under 150 | ✅ | - | - | 5 | 45.78 |
| 21 | a vegetarian dinner without dairy under 350 | ✅ | - | - | 4 | 41.46 |
| 22 | chicken biryani for two | ✅ | - | - | 4 | 37.61 |
| 23 | jain food, gluten free | ✅ | - | - | 5 | 43.02 |
| 24 | chinese food, I am allergic to soy | ✅ | - | - | 3 | 27.75 |
| 25 | make it two | ✅ | - | - | 0 | 11.46 |
| 26 | egg fried rice please | ✅ | - | - | 2 | 20.18 |
| 27 | a dessert under 150 | ✅ | - | - | 5 | 42.31 |
| 28 | a vegetarian dinner without dairy under 350 | ✅ | - | - | 4 | 35.47 |
| 29 | chicken biryani for two | ✅ | - | - | 4 | 33.32 |
| 30 | jain food, gluten free | ✅ | - | - | 4 | 36.2 |
| 31 | chinese food, I am allergic to soy | ✅ | - | - | 2 | 22.01 |
| 32 | make it two | ✅ | - | - | 0 | 11.34 |
| 33 | egg fried rice please | ✅ | - | - | 1 | 17.4 |
| 34 | a dessert under 150 | ✅ | - | - | 4 | 39.69 |
| 35 | a vegetarian dinner without dairy under 350 | ✅ | - | - | 4 | 37.09 |
| 36 | chicken biryani for two | ✅ | - | - | 4 | 38.23 |
| 37 | jain food, gluten free | ✅ | - | - | 4 | 33.86 |
| 38 | chinese food, I am allergic to soy | ✅ | - | - | 2 | 20.54 |
| 39 | make it two | ✅ | - | - | 0 | 11.14 |
| 40 | egg fried rice please | ✅ | - | - | 1 | 17.65 |
| 101 | order 12 veg dum biryanis for the office party | ✅ | - | - | 4 | 37.74 |
