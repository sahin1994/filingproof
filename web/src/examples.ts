/** Questions to start with. The engine has answered, or rightly refused, each one in a test run. */
export const EXAMPLES: Record<string, string[]> = {
  Figures: [
    "What were Apple's sales in Greater China in fiscal 2024?",
    'How much did IBM spend on advertising in fiscal 2025?',
    "What were Walmart's total assets at the end of fiscal 2026?",
    'How many people did ConocoPhillips employ at the end of fiscal 2023?',
    'How much did FedEx pay for ShopRunner in fiscal 2021?',
  ],
  Explanations: [
    "Why did Apple's iPhone revenue fall in fiscal 2023?",
    "Why did FedEx's operating income improve in fiscal 2024?",
    'Did Walmart split its shares in fiscal 2024?',
    "What lifted Apple's iPhone sales in fiscal 2022?",
  ],
  'Not in the filing': [
    'How many Apple stores were open in India at the end of fiscal 2026?',
    'How much revenue did IBM earn from quantum computing in fiscal 2025?',
    'How much did Walmart earn from selling bananas in fiscal 2024?',
  ],
}
