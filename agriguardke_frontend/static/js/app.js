// Shared frontend interactions. Form validation is attached on the yield page.
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-confirm]').forEach((element) => {
    element.addEventListener('click', (event) => {
      if (!window.confirm(element.dataset.confirm)) event.preventDefault();
    });
  });

  const welcomeToast = document.getElementById('welcome-toast');
  if (welcomeToast) {
    const welcomeKey = 'agriguardke-welcome-seen';
    let hasSeenWelcome = false;

    try {
      hasSeenWelcome = localStorage.getItem(welcomeKey) === 'true';
    } catch (error) {}

    if (!hasSeenWelcome) {
      welcomeToast.hidden = false;

      try {
        localStorage.setItem(welcomeKey, 'true');
      } catch (error) {}

      const closeWelcome = () => {
        welcomeToast.classList.add('welcome-toast-leaving');
        window.setTimeout(() => {
          welcomeToast.hidden = true;
        }, 240);
      };

      welcomeToast.querySelector('.welcome-toast-close')
        .addEventListener('click', closeWelcome);

      window.setTimeout(closeWelcome, 7000);
    }
  }

  const weatherCounty = document.getElementById('weather-county');
  const weatherForecast = document.getElementById('weather-forecast');
  const weatherStatus = document.getElementById('weather-status');
  const weatherRefreshInterval = 7 * 24 * 60 * 60 * 1000;

  if (!weatherCounty || !weatherForecast || !weatherStatus) return;

  const weatherLabels = {
    0: 'Clear', 1: 'Mostly clear', 2: 'Partly cloudy', 3: 'Overcast',
    45: 'Fog', 48: 'Rime fog', 51: 'Light drizzle', 53: 'Drizzle',
    55: 'Heavy drizzle', 61: 'Light rain', 63: 'Rain', 65: 'Heavy rain',
    71: 'Light snow', 73: 'Snow', 75: 'Heavy snow', 80: 'Rain showers',
    81: 'Rain showers', 82: 'Heavy showers', 95: 'Thunderstorm',
    96: 'Storm with hail', 99: 'Storm with hail'
  };

  const weatherIcons = {
    0: '☀', 1: '◌', 2: '◒', 3: '☁', 45: '≋', 48: '≋',
    51: '·', 53: '·', 55: '·', 61: '⌁', 63: '⌁', 65: '⌁',
    71: '✦', 73: '✦', 75: '✦', 80: '⌁', 81: '⌁', 82: '⌁',
    95: 'ϟ', 96: 'ϟ', 99: 'ϟ'
  };

  const renderWeather = async () => {
    const option = weatherCounty.selectedOptions[0];
    const lat = option.dataset.lat;
    const lon = option.dataset.lon;

    weatherStatus.textContent = `Loading forecast for ${option.textContent.trim()}…`;
    weatherForecast.innerHTML = '';

    try {
      const params = new URLSearchParams({
        latitude: lat,
        longitude: lon,
        daily: 'weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max',
        forecast_days: '7',
        timezone: 'Africa/Nairobi'
      });
      const response = await fetch(`https://api.open-meteo.com/v1/forecast?${params}`, {
        cache: 'no-store'
      });
      if (!response.ok) throw new Error('Weather request failed');
      const data = await response.json();

      weatherStatus.textContent = `${option.textContent.trim()} · updated from the live forecast`;
      weatherForecast.innerHTML = data.daily.time.map((date, index) => {
        const code = data.daily.weather_code[index];
        const day = new Intl.DateTimeFormat('en-KE', { weekday: 'short' }).format(new Date(`${date}T12:00:00`));
        return `<div class="forecast-row">
          <strong>${day}</strong>
          <span class="forecast-icon" aria-hidden="true">${weatherIcons[code] || '·'}</span>
          <span class="forecast-condition">${weatherLabels[code] || 'Forecast'}</span>
          <span class="forecast-temp">${Math.round(data.daily.temperature_2m_max[index])}° / ${Math.round(data.daily.temperature_2m_min[index])}°</span>
          <span class="forecast-rain">${data.daily.precipitation_probability_max[index] ?? 0}% rain</span>
        </div>`;
      }).join('');
    } catch (error) {
      weatherStatus.textContent = 'Live weather is unavailable right now.';
      weatherForecast.innerHTML = '<p class="weather-fallback">Choose a county tool below to continue with the stored climate context.</p>';
    }
  };

  weatherCounty.addEventListener('change', renderWeather);
  renderWeather();
  window.setInterval(renderWeather, weatherRefreshInterval);

  const cropCarousel = document.getElementById('crop-carousel');
  if (!cropCarousel) return;

  const crops = [
    {
      id: 'maize',
      name: 'Maize',
      image: 'maize.jpg',
      family: 'Cereal',
      cue: 'Season & rainfall',
      description: 'A staple cereal grown across Kenya; variety, season and rainfall shape local planning.',
      profile: [0.82, 0.72, 0.58, 0.68, 0.86]
    },
    {
      id: 'beans',
      name: 'Beans',
      image: 'beans.jpg',
      family: 'Legume',
      cue: 'Intercrop planning',
      description: 'Common dry beans are often grown alongside maize in mixed smallholder fields.',
      profile: [0.62, 0.54, 0.66, 0.76, 0.65]
    },
    {
      id: 'potato',
      name: 'Potato',
      image: 'potatoes.jpg',
      family: 'Tuber crop',
      cue: 'Cool highlands',
      description: 'A cool-highland crop widely grown around Nyandarua, Nakuru and Meru.',
      profile: [0.7, 0.38, 0.52, 0.82, 0.76]
    },
    {
      id: 'sorghum',
      name: 'Sorghum',
      image: 'sorghum.jpg',
      family: 'Cereal',
      cue: 'Drier areas',
      description: 'A hardy staple cereal used as an alternative to maize in drier production areas.',
      profile: [0.4, 0.88, 0.8, 0.62, 0.57]
    },
    {
      id: 'millet',
      name: 'Millet',
      image: 'millet.jpeg',
      family: 'Cereal',
      cue: 'Monitor early growth',
      description: 'A small-grain cereal; monitor early growth for downy mildew and stem or ear borers.',
      profile: [0.38, 0.82, 0.74, 0.6, 0.5]
    },
    {
      id: 'mung-bean',
      name: 'Mung bean',
      image: 'mungbean.jpeg',
      family: 'Legume',
      cue: 'Eastern counties',
      description: 'A short-season pulse grown in Kenya, including in the drier eastern counties.',
      profile: [0.45, 0.74, 0.68, 0.66, 0.56]
    },
    {
      id: 'cowpea',
      name: 'Cowpea',
      image: 'cowpea.jpeg',
      family: 'Legume',
      cue: 'Warm, dry areas',
      description: 'A food and forage legume commonly grown in warm, drier parts of the country.',
      profile: [0.42, 0.86, 0.78, 0.62, 0.58]
    },
    {
      id: 'sweet-potato',
      name: 'Sweet potato',
      image: 'sweetpotatoes.jpeg',
      family: 'Root crop',
      cue: 'Local varieties',
      description: 'A widely grown root crop; locally suited varieties and planting material matter.',
      profile: [0.64, 0.68, 0.7, 0.68, 0.72]
    },
    {
      id: 'cassava',
      name: 'Cassava',
      image: 'cassava.jpeg',
      family: 'Root crop',
      cue: 'Clean planting material',
      description: 'An important food-security crop in western and coastal Kenya; use healthy cuttings.',
      profile: [0.56, 0.84, 0.74, 0.72, 0.7]
    },
    {
      id: 'wheat',
      name: 'Wheat',
      image: 'wheat.jpeg',
      family: 'Cereal',
      cue: 'Highland production',
      description: 'A cereal crop grown in Kenya’s highlands and parts of the Rift Valley.',
      profile: [0.68, 0.48, 0.56, 0.78, 0.76]
    },
    {
      id: 'rice',
      name: 'Rice',
      image: 'rice.jpeg',
      family: 'Cereal',
      cue: 'Water management',
      description: 'A cereal grown largely in irrigated schemes, including Mwea, Ahero and Bunyala.',
      profile: [0.9, 0.76, 0.64, 0.7, 0.74]
    },
    {
      id: 'banana',
      name: 'Banana',
      image: 'banana.jpeg',
      family: 'Fruit crop',
      cue: 'Perennial crop',
      description: 'A perennial food and fruit crop; local variety and water availability influence management.',
      profile: [0.8, 0.72, 0.68, 0.72, 0.8]
    }
  ];

  const cropImages = [
    document.getElementById('crop-feature-image'),
    document.getElementById('crop-feature-image-next')
  ];
  let visibleCropImage = cropImages[0];
  const cropTitle = document.getElementById('plant-panel-title');
  const cropDescription = document.getElementById('crop-description');
  const cropSelector = document.getElementById('crop-selector');
  const cropFamily = document.getElementById('crop-family');
  const cropMetric = document.getElementById('crop-metric');
  const cropCue = document.getElementById('crop-cue');
  const radarStack = document.querySelector('.radar-profile-stack');
  let visibleRadarLayer = radarStack.querySelector('.radar-profile-layer');
  const secondRadarLayer = visibleRadarLayer.cloneNode(true);
  secondRadarLayer.classList.remove('is-visible');
  secondRadarLayer.setAttribute('aria-hidden', 'true');
  secondRadarLayer.querySelectorAll('[id]').forEach((element) => element.removeAttribute('id'));
  radarStack.append(secondRadarLayer);
  const radarLayers = [visibleRadarLayer, secondRadarLayer];
  const carouselStatus = document.getElementById('crop-carousel-status');
  const rotationToggle = document.getElementById('crop-rotation-toggle');
  const cropInterval = 12000;
  const radarCenter = { x: 170, y: 120 };
  const radarVertices = [
    { x: 170, y: 35 },
    { x: 258, y: 99 },
    { x: 224, y: 203 },
    { x: 116, y: 203 },
    { x: 82, y: 99 }
  ];
  let activeCropIndex = 0;
  let imageRequestId = 0;
  let rotationTimer = null;
  let rotationRunning = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const updateRadarLayer = (layer, crop) => {
    layer.querySelector('.radar-title').textContent = `${crop.name} planning profile`;
    layer.querySelector('.radar-chart').setAttribute(
      'aria-label',
      `Illustrative ${crop.name} planning profile; not a model score or crop suitability rating`
    );

    const points = radarVertices.map((vertex, index) => {
      const value = crop.profile[index];
      const x = radarCenter.x + (vertex.x - radarCenter.x) * value;
      const y = radarCenter.y + (vertex.y - radarCenter.y) * value;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    layer.querySelector('.radar-area').setAttribute('points', points.join(' '));
  };

  const renderCrop = async (cropIndex = activeCropIndex) => {
    const requestId = ++imageRequestId;
    const crop = crops[cropIndex];

    if (cropIndex !== activeCropIndex) {
      const nextImage = cropImages.find((image) => image !== visibleCropImage);
      const nextRadarLayer = radarLayers.find((layer) => layer !== visibleRadarLayer);
      nextImage.src = `/cropimages/${encodeURIComponent(crop.image)}`;

      try {
        await nextImage.decode();
      } catch (error) {
        if (requestId === imageRequestId) {
          cropSelector.value = crops[activeCropIndex].id;
          carouselStatus.textContent = `Could not load the ${crop.name} photo. Keeping ${crops[activeCropIndex].name} in view.`;
        }
        return;
      }

      if (requestId !== imageRequestId) return;

      updateRadarLayer(nextRadarLayer, crop);
      nextRadarLayer.classList.add('is-visible');
      nextRadarLayer.removeAttribute('aria-hidden');
      visibleRadarLayer.classList.remove('is-visible');
      visibleRadarLayer.setAttribute('aria-hidden', 'true');
      visibleRadarLayer = nextRadarLayer;
      nextImage.alt = `${crop.name} crop`;
      nextImage.removeAttribute('aria-hidden');
      nextImage.classList.add('is-visible');
      visibleCropImage.classList.remove('is-visible');
      visibleCropImage.alt = '';
      visibleCropImage.setAttribute('aria-hidden', 'true');
      visibleCropImage = nextImage;
      activeCropIndex = cropIndex;
    } else {
      updateRadarLayer(visibleRadarLayer, crop);
    }

    cropTitle.textContent = crop.name;
    cropDescription.textContent = crop.description;
    cropSelector.value = crop.id;
    cropFamily.textContent = crop.family;
    cropMetric.textContent = crop.name;
    cropCue.textContent = crop.cue;
    carouselStatus.textContent = `Showing ${crop.name}, ${activeCropIndex + 1} of ${crops.length}. Automatic rotation ${rotationRunning ? 'on' : 'paused'}.`;
  };

  const pauseRotation = () => {
    rotationRunning = false;
    window.clearInterval(rotationTimer);
    rotationTimer = null;
    rotationToggle.textContent = 'Resume rotation';
    rotationToggle.setAttribute('aria-pressed', 'false');
  };

  const startRotation = () => {
    window.clearInterval(rotationTimer);
    rotationRunning = true;
    rotationTimer = window.setInterval(() => {
      renderCrop((activeCropIndex + 1) % crops.length);
    }, cropInterval);
    rotationToggle.textContent = 'Pause rotation';
    rotationToggle.setAttribute('aria-pressed', 'true');
  };

  cropSelector.addEventListener('change', () => {
    pauseRotation();
    renderCrop(crops.findIndex((crop) => crop.id === cropSelector.value));
  });

  document.getElementById('crop-previous').addEventListener('click', () => {
    pauseRotation();
    renderCrop((activeCropIndex - 1 + crops.length) % crops.length);
  });

  document.getElementById('crop-next').addEventListener('click', () => {
    pauseRotation();
    renderCrop((activeCropIndex + 1) % crops.length);
  });

  rotationToggle.addEventListener('click', () => {
    if (rotationRunning) pauseRotation();
    else startRotation();
    renderCrop();
  });

  renderCrop();
  if (rotationRunning) startRotation();
  else pauseRotation();
});

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('svg[data-history-data]').forEach((chart) => {
    const data = document.getElementById(chart.dataset.historyData);
    const tooltip = chart.parentElement.querySelector('.yield-history-tooltip');
    if (!data || !tooltip) return;

    const points = JSON.parse(data.textContent)
      .filter((point) => Number.isFinite(point.year) && Number.isFinite(point.yield))
      .sort((a, b) => a.year - b.year);
    if (!points.length) return;

    const namespace = 'http://www.w3.org/2000/svg';
    const width = 800;
    const height = 320;
    const margin = { top: 20, right: 26, bottom: 48, left: 70 };
    const plotWidth = width - margin.left - margin.right;
    const plotHeight = height - margin.top - margin.bottom;
    const firstYear = 2020;
    const lastYear = Math.max(
      firstYear,
      points[points.length - 1].year,
      Number(chart.dataset.through) || firstYear
    );
    const highestYield = Math.max(...points.map((point) => point.yield));
    const desiredMaximum = Math.max(0.1, highestYield * 1.15);
    const stepMagnitude = 10 ** Math.floor(Math.log10(desiredMaximum / 4));
    const normalizedStep = desiredMaximum / 4 / stepMagnitude;
    const niceStep = normalizedStep <= 1 ? 1 : normalizedStep <= 2 ? 2 : normalizedStep <= 5 ? 5 : 10;
    const yStep = niceStep * stepMagnitude;
    const yMaximum = Math.ceil(desiredMaximum / yStep) * yStep;
    const x = (year) => margin.left + (
      lastYear === firstYear
        ? plotWidth / 2
        : ((year - firstYear) / (lastYear - firstYear)) * plotWidth
    );
    const y = (value) => margin.top + plotHeight - (value / yMaximum) * plotHeight;
    const add = (tag, attributes, parent = chart) => {
      const element = document.createElementNS(namespace, tag);
      Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
      parent.append(element);
      return element;
    };

    const fillId = `yield-history-fill-${chart.id}`;
    const tooltipId = `yield-history-tooltip-${chart.id}`;
    tooltip.id = tooltipId;
    const defs = add('defs', {});
    const gradient = add('linearGradient', { id: fillId, x1: '0', x2: '0', y1: '0', y2: '1' }, defs);
    add('stop', { offset: '0%', 'stop-color': '#70b99a', 'stop-opacity': '.32' }, gradient);
    add('stop', { offset: '100%', 'stop-color': '#70b99a', 'stop-opacity': '0' }, gradient);

    for (let value = 0; value <= yMaximum + yStep / 100; value += yStep) {
      const position = y(value);
      add('line', {
        x1: margin.left, x2: width - margin.right, y1: position, y2: position,
        class: 'yield-chart-gridline'
      });
      const label = add('text', {
        x: margin.left - 12, y: position + 4, 'text-anchor': 'end',
        class: 'yield-chart-axis-label'
      });
      label.textContent = String(Number(value.toFixed(4)));
    }

    for (let year = firstYear; year <= lastYear; year += 1) {
      const position = x(year);
      add('line', {
        x1: position, x2: position, y1: margin.top, y2: height - margin.bottom,
        class: 'yield-chart-gridline yield-chart-gridline-vertical'
      });
      const label = add('text', {
        x: position, y: height - 17, 'text-anchor': 'middle',
        class: 'yield-chart-axis-label'
      });
      label.textContent = String(year);
    }

    const segments = [];
    points.forEach((point, index) => {
      if (index === 0 || point.year > points[index - 1].year + 1) segments.push([]);
      segments[segments.length - 1].push(point);
    });
    const line = segments.map((segment) => segment.map((point, index) =>
      `${index ? 'L' : 'M'} ${x(point.year).toFixed(1)} ${y(point.yield).toFixed(1)}`
    ).join(' ')).join(' ');
    const baseline = y(0);
    add('path', {
      d: segments.map((segment) => {
        const segmentLine = segment.map((point, index) =>
          `${index ? 'L' : 'M'} ${x(point.year).toFixed(1)} ${y(point.yield).toFixed(1)}`
        ).join(' ');
        return `${segmentLine} L ${x(segment[segment.length - 1].year).toFixed(1)} ${baseline.toFixed(1)} L ${x(segment[0].year).toFixed(1)} ${baseline.toFixed(1)} Z`;
      }).join(' '),
      class: 'yield-chart-area',
      style: `fill: url(#${fillId})`
    });
    add('path', { d: line, class: 'yield-chart-line' });

    const showTooltip = (point, circle) => {
      tooltip.textContent = `${point.year}: ${point.yield.toFixed(2)} t/ha`;
      tooltip.hidden = false;
      const bounds = chart.getBoundingClientRect();
      tooltip.style.left = `${(x(point.year) / width) * bounds.width}px`;
      tooltip.style.top = `${(y(point.yield) / height) * bounds.height}px`;
      circle.setAttribute('aria-describedby', tooltipId);
    };
    const hideTooltip = (circle) => {
      tooltip.hidden = true;
      circle.removeAttribute('aria-describedby');
    };

    points.forEach((point) => {
      const circle = add('circle', {
        cx: x(point.year), cy: y(point.yield), r: 6,
        class: 'yield-chart-point', tabindex: '0',
        'aria-label': `${point.year}: ${point.yield.toFixed(2)} tonnes per hectare`
      });
      const title = add('title', {}, circle);
      title.textContent = `${point.year}: ${point.yield.toFixed(2)} t/ha`;
      circle.addEventListener('pointerenter', () => showTooltip(point, circle));
      circle.addEventListener('pointerleave', () => hideTooltip(circle));
      circle.addEventListener('focus', () => showTooltip(point, circle));
      circle.addEventListener('blur', () => hideTooltip(circle));
    });
  });
});
