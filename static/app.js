const tabs = document.querySelectorAll('.tab');
const panels = document.querySelectorAll('.tab-panel');
const holdingsTable = document.getElementById('holdingsTable');
const brokerSelect = document.getElementById('brokerSelect');
const accountSelect = document.getElementById('accountSelect');
const holdingForm = document.getElementById('holdingForm');
const holdingId = document.getElementById('holdingId');
const totalValue = document.getElementById('totalValue');
const refreshQuotesButton = document.getElementById('refreshQuotes');
const brokerList = document.getElementById('brokerList');
const accountList = document.getElementById('accountList');
const brokerForm = document.getElementById('brokerForm');
const accountForm = document.getElementById('accountForm');
const filterType = document.getElementById('filterType');
const filterValue = document.getElementById('filterValue');
const aggregationType = document.getElementById('aggregationType');
const refreshHistoryButton = document.getElementById('refreshHistory');
const historyStatus = document.getElementById('historyStatus');

let holdings = [];
let brokers = [];
let accounts = [];
let aggregationChart;
let historyChart;
let summaryData = {};

const currencyFormatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  maximumFractionDigits: 2,
});

const numberFormatter = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 0,
  maximumFractionDigits: 6,
});

const api = (path, options = {}) =>
  fetch(path, {
    headers: {
      'Content-Type': 'application/json',
    },
    ...options,
  }).then(async (response) => {
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || 'Request failed');
    }
    return data;
  });

const setActiveTab = (tabName) => {
  tabs.forEach((tab) => tab.classList.toggle('active', tab.dataset.tab === tabName));
  panels.forEach((panel) => panel.classList.toggle('active', panel.id === tabName));
};

tabs.forEach((tab) => {
  tab.addEventListener('click', () => setActiveTab(tab.dataset.tab));
});

const populateSelect = (select, items, valueKey, labelKey) => {
  select.innerHTML = '';
  items.forEach((item) => {
    const option = document.createElement('option');
    option.value = item[valueKey];
    option.textContent = item[labelKey];
    select.appendChild(option);
  });
};

const refreshDropdowns = () => {
  populateSelect(brokerSelect, brokers, 'id', 'name');
  populateSelect(document.getElementById('accountBroker'), brokers, 'id', 'name');

  const accountOptions = accounts.map((account) => ({
    id: account.id,
    label: `${account.broker_name} • ${account.account_number}${account.label ? ` (${account.label})` : ''}`,
  }));
  populateSelect(accountSelect, accountOptions, 'id', 'label');
};

const renderHoldings = () => {
  holdingsTable.innerHTML = '';
  holdings.forEach((holding) => {
    const row = document.createElement('tr');
    row.innerHTML = `
      <td>${holding.symbol}</td>
      <td>${numberFormatter.format(holding.shares)}</td>
      <td>${currencyFormatter.format(holding.cost_basis)}</td>
      <td>${holding.acquired_date}</td>
      <td>${holding.broker_name}</td>
      <td>${holding.account_number}${holding.account_label ? ` (${holding.account_label})` : ''}</td>
      <td><code>${holding.other_metadata}</code></td>
      <td>
        <button class="ghost" data-action="edit" data-id="${holding.id}">Edit</button>
        <button class="ghost" data-action="delete" data-id="${holding.id}">Delete</button>
      </td>
    `;
    holdingsTable.appendChild(row);
  });
};

const renderBrokers = () => {
  brokerList.innerHTML = '';
  brokers.forEach((broker) => {
    const item = document.createElement('li');
    item.textContent = broker.name;
    brokerList.appendChild(item);
  });
};

const renderAccounts = () => {
  accountList.innerHTML = '';
  accounts.forEach((account) => {
    const item = document.createElement('li');
    const label = account.label ? ` (${account.label})` : '';
    item.textContent = `${account.broker_name} • ${account.account_number}${label}`;
    accountList.appendChild(item);
  });
};

const updateSummary = async () => {
  summaryData = await api('/api/summary');
  totalValue.textContent = currencyFormatter.format(summaryData.portfolio_value || 0);
  updateAggregationChart();
};

const updateAggregationChart = () => {
  const dataSets = {
    symbol: summaryData.by_symbol || {},
    account: summaryData.by_account || {},
    label: summaryData.by_label || {},
  };
  const selectedGroup = aggregationType.value;
  const dataset = dataSets[selectedGroup] || {};
  const labels = Object.keys(dataset);
  const values = labels.map((label) => dataset[label]);

  const chartData = {
    labels,
    datasets: [
      {
        label: `Value by ${selectedGroup}`,
        data: values,
        backgroundColor: '#3b5bdb',
      },
    ],
  };

  if (aggregationChart) {
    aggregationChart.data = chartData;
    aggregationChart.update();
    return;
  }

  const ctx = document.getElementById('aggregationChart');
  aggregationChart = new Chart(ctx, {
    type: 'bar',
    data: chartData,
    options: {
      responsive: true,
      plugins: {
        legend: { display: false },
      },
      scales: {
        y: {
          ticks: {
            callback: (value) => currencyFormatter.format(value),
          },
        },
      },
    },
  });
};

const updateFilterOptions = () => {
  const type = filterType.value;
  let options = [];

  if (type === 'symbol') {
    const symbols = Array.from(new Set(holdings.map((holding) => holding.symbol)));
    options = symbols.map((symbol) => ({ value: symbol, label: symbol }));
  } else if (type === 'account') {
    options = accounts.map((account) => ({
      value: account.account_number,
      label: `${account.account_number} (${account.broker_name})`,
    }));
  } else if (type === 'label') {
    const labels = Array.from(
      new Set(accounts.map((account) => account.label || 'Unlabeled')),
    );
    options = labels.map((label) => ({ value: label, label }));
  } else {
    options = [{ value: '', label: 'All holdings' }];
  }

  filterValue.innerHTML = '';
  options.forEach((option) => {
    const item = document.createElement('option');
    item.value = option.value;
    item.textContent = option.label;
    filterValue.appendChild(item);
  });
};

const updateHistoryChart = async () => {
  const type = filterType.value;
  const value = filterValue.value;
  const query = new URLSearchParams();
  query.append('filter_type', type);
  if (value) {
    query.append('filter_value', value);
  }
  const history = await api(`/api/portfolio-history?${query.toString()}`);

  const labels = history.map((row) => row.date);
  const values = history.map((row) => row.total_value);

  const chartData = {
    labels,
    datasets: [
      {
        label: 'Total value',
        data: values,
        borderColor: '#3b5bdb',
        backgroundColor: 'rgba(59, 91, 219, 0.2)',
        fill: true,
        tension: 0.3,
      },
    ],
  };

  if (historyChart) {
    historyChart.data = chartData;
    historyChart.update();
    return;
  }

  const ctx = document.getElementById('historyChart');
  historyChart = new Chart(ctx, {
    type: 'line',
    data: chartData,
    options: {
      responsive: true,
      plugins: {
        legend: { display: false },
      },
      scales: {
        y: {
          ticks: {
            callback: (value) => currencyFormatter.format(value),
          },
        },
      },
    },
  });
};

const resetHoldingForm = () => {
  holdingId.value = '';
  holdingForm.reset();
};

holdingsTable.addEventListener('click', async (event) => {
  const button = event.target.closest('button');
  if (!button) return;
  const id = button.dataset.id;
  const action = button.dataset.action;

  if (action === 'edit') {
    const holding = holdings.find((item) => item.id === Number(id));
    if (!holding) return;
    holdingId.value = holding.id;
    document.getElementById('symbol').value = holding.symbol;
    document.getElementById('shares').value = holding.shares;
    document.getElementById('costBasis').value = holding.cost_basis;
    document.getElementById('acquiredDate').value = holding.acquired_date;
    brokerSelect.value = holding.broker_id;
    accountSelect.value = holding.account_id;
    document.getElementById('otherMetadata').value = holding.other_metadata;
  }

  if (action === 'delete') {
    await api(`/api/holdings/${id}`, { method: 'DELETE' });
    await loadData();
  }
});

holdingForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const payload = {
    symbol: document.getElementById('symbol').value,
    shares: document.getElementById('shares').value,
    cost_basis: document.getElementById('costBasis').value,
    acquired_date: document.getElementById('acquiredDate').value,
    broker_id: brokerSelect.value,
    account_id: accountSelect.value,
    other_metadata: (() => {
      try {
        return JSON.parse(document.getElementById('otherMetadata').value || '{}');
      } catch (error) {
        return { notes: document.getElementById('otherMetadata').value };
      }
    })(),
  };

  if (holdingId.value) {
    await api(`/api/holdings/${holdingId.value}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  } else {
    await api('/api/holdings', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  resetHoldingForm();
  await loadData();
});

document.getElementById('resetHolding').addEventListener('click', resetHoldingForm);

brokerForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const payload = { name: document.getElementById('brokerName').value };
  await api('/api/brokers', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  brokerForm.reset();
  await loadData();
});

accountForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const payload = {
    broker_id: document.getElementById('accountBroker').value,
    account_number: document.getElementById('accountNumber').value,
    label: document.getElementById('accountLabel').value,
  };
  await api('/api/accounts', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  accountForm.reset();
  await loadData();
});

filterType.addEventListener('change', async () => {
  updateFilterOptions();
  await updateHistoryChart();
});

filterValue.addEventListener('change', updateHistoryChart);

aggregationType.addEventListener('change', updateAggregationChart);

refreshQuotesButton.addEventListener('click', async () => {
  historyStatus.textContent = 'Fetching live quotes from Alpha Vantage...';
  try {
    const symbols = Array.from(new Set(holdings.map((holding) => holding.symbol)));
    for (const symbol of symbols) {
      await api(`/api/quote?symbol=${symbol}`);
    }
    historyStatus.textContent = 'Quotes refreshed and stored locally.';
    await updateSummary();
  } catch (error) {
    historyStatus.textContent = `Unable to refresh quotes: ${error.message}`;
  }
});

refreshHistoryButton.addEventListener('click', async () => {
  const symbol = filterType.value === 'symbol' ? filterValue.value : holdings[0]?.symbol;
  if (!symbol) return;
  historyStatus.textContent = `Refreshing ${symbol} history from Alpha Vantage...`;
  try {
    await api('/api/refresh-history', {
      method: 'POST',
      body: JSON.stringify({ symbol }),
    });
    historyStatus.textContent = `History refreshed for ${symbol}.`;
    await updateHistoryChart();
    await updateSummary();
  } catch (error) {
    historyStatus.textContent = `Unable to refresh history: ${error.message}`;
  }
});

const loadData = async () => {
  brokers = await api('/api/brokers');
  accounts = await api('/api/accounts');
  holdings = await api('/api/holdings');
  refreshDropdowns();
  renderHoldings();
  renderBrokers();
  renderAccounts();
  updateFilterOptions();
  await updateSummary();
  await updateHistoryChart();
};

loadData();
