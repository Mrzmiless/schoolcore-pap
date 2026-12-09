// The account can appear standalone or inside the main navigation.
if (window.self !== window.top && new URLSearchParams(location.search).get('embedded') === '1') {
  document.documentElement.classList.add('embedded');
}
