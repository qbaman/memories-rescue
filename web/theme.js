// Set the palette synchronously in the head, before any page content paints.
(() => {
  const key = 'qbaman-theme'
  const root = document.documentElement
  const system = matchMedia('(prefers-color-scheme: light)')
  let choice
  function apply() {
    const light = choice === 'light' || (choice !== 'dark' && system.matches)
    root.dataset.theme = light ? 'light' : 'dark'
    root.style.colorScheme = root.dataset.theme
    document.querySelector('meta[name="theme-color"]').content = light ? '#ffffff' : '#000000'
    const button = document.getElementById('themeBtn')
    if (button) {
      button.title = light ? 'Switch to dark mode' : 'Switch to light mode'
      button.setAttribute('aria-label', button.title)
    }
  }
  function sync() {
    try { choice = localStorage.getItem(key) } catch {}
    apply()
  }
  sync()
  system.addEventListener('change', apply)
  addEventListener('pageshow', sync)
  addEventListener('storage', event => {
    if (event.key === key || event.key === null) sync()
  })
  document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('themeBtn')
    if (!button) return
    apply()
    for (const type of ['pointerdown','touchstart']) {
      button.addEventListener(type, event => event.stopPropagation())
    }
    button.addEventListener('click', () => {
      choice = root.dataset.theme === 'dark' ? 'light' : 'dark'
      try { localStorage.setItem(key, choice) } catch {}
      apply()
    })
  })
})()
