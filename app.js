const el = (id) => document.getElementById(id);

const state = {
  chart: null,
};

function setLoading(loading) {
  el('analyzeBtn').disabled = loading;
  el('analyzeBtn').textContent = loading ? 'Analyzing…' : 'Analyze';
}

function setSentimentBadge(sentiment) {
  const badge = el('sentimentBadge');
  badge.textContent = sentiment || 'Neutral';
  badge.classList.remove('bullish', 'bearish');
  if (sentiment === 'Bullish') badge.classList.add('bullish');
  if (sentiment === 'Bearish') badge.classList.add('bearish');
}

function renderChart(labels, data) {
  const ctx = document.getElementById('chart');
  if (state.chart) state.chart.destroy();
  state.chart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        label: 'Price',
        data,
        fill: false,
        borderColor: '#4f8cff',
        backgroundColor: 'rgba(79,140,255,0.2)',
        tension: 0.25,
        pointRadius: 0,
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { grid: { color: 'rgba(255,255,255,0.06)' }, ticks: { color: '#9aa3b2' }},
        y: { grid: { color: 'rgba(255,255,255,0.06)' }, ticks: { color: '#9aa3b2' }}
      },
      plugins: { legend: { display: false } }
    }
  });
}

async function analyze() {
  const query = el('query').value.trim();
  const symbol = el('symbol').value.trim();
  if (!query) {
    el('advice').textContent = 'Please type a query first.';
    return;
  }
  setLoading(true);
  setSentimentBadge('Neutral');
  el('advice').textContent = 'Thinking...';

  try {
    const res = await fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, symbol: symbol || null })
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    el('advice').textContent = data.advice;
    setSentimentBadge(data.sentiment);
    renderChart(data.chart.labels, data.chart.data);
    el('ts').textContent = `Updated: ${new Date(data.ts).toLocaleString()}`;
  } catch (e) {
    console.error(e);
    el('advice').textContent = 'Error fetching analysis. Check server logs.';
  } finally {
    setLoading(false);
  }
}

function exampleFill() {
  el('symbol').value = 'EUR/USD';
  el('query').value = 'Analyze EUR/USD for today. Focus on key levels and risk.';
}

function wire() {
  el('analyzeBtn').addEventListener('click', analyze);
  el('exampleBtn').addEventListener('click', () => { exampleFill(); analyze(); });
  el('query').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); analyze(); }
  });

  // Initial chart with static data
  const labels = Array.from({length: 30}, (_, i) => `Day ${i+1}`);
  const data = labels.map((_, i) => 100 + Math.sin(i/3) * 2 + i*0.1);
  renderChart(labels, data);
  el('ts').textContent = 'Ready';
}

document.addEventListener('DOMContentLoaded', wire);