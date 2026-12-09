/* ============================================================
   智护 3.0 · motion.js —— GSAP 动画统一入口
   约定：
   1. 只动 transform / opacity；时长语义与 care.css 的 --dur-* / --ease 一致
   2. prefers-reduced-motion 或 GSAP 未加载时，arm() 返回 false，
      交回 care.js 原有 CSS 动效路径（含直达终态的降级分支）
   3. 视口外不跑：计数与波纹入场由 ScrollTrigger/IntersectionObserver 触发；
      循环光圈在视口外暂停，隐藏标签页暂停全部 CSS 循环
   4. 同屏主角特效仅 2 处（地图定位光圈 / SOS 波纹，均为 CSS 循环）
   ============================================================ */
(function () {
  'use strict';
  const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  const reduce = () => matchMedia('(prefers-reduced-motion:reduce)').matches;
  const fine = () => matchMedia('(hover:hover) and (pointer:fine)').matches;
  const hasGsap = () => typeof window.gsap !== 'undefined';
  const ok = () => hasGsap() && !reduce();

  let lastArmKey = '', transLast = '__init__', fadeTl = null, entranceTl = null, pendingFn = null;
  let armTriggers = [], loopObs = null, hidden = [], chatCount = -1, installed = false;
  const hoverBound = new WeakSet();

  if (hasGsap() && window.ScrollTrigger) gsap.registerPlugin(ScrollTrigger);

  /* ---------- 救援：任何异常路径都不允许内容停留在不可见状态 ---------- */
  function rescue() {
    hidden.forEach(el => {
      if (!el.isConnected) return;
      el.style.opacity = ''; el.style.transform = '';
    });
    hidden = [];
    $$('#main-content .chart .bar').forEach(b => { b.classList.add('grown'); b.style.transform = ''; b.removeAttribute('transform'); });
  }
  function track(els) { for (const el of els) hidden.push(el); }

  /* ---------- 页面切换：淡出 0.2s → 渲染 → 淡入 0.25s（退场快于进场） ---------- */
  function keyOf() {
    if (typeof S === 'undefined' || !S) return '__none__';
    return S.user ? S.view + '/' + S.page + '/' + S.tab : 'login';
  }
  function fadeIn() {
    const n = $('#root') && $('#root').firstElementChild;
    if (n) gsap.fromTo(n, { opacity: 0 }, { opacity: 1, duration: .25, ease: 'power2.out' });
  }
  function trans(fn) {
    const k = keyOf();
    if (!ok()) { transLast = k; fn(); return; }
    const changed = k !== transLast;
    if (!changed) {
      // Input and action results must reach the DOM before the next click.
      // Finish decorative transitions instead of queueing a stale form render.
      if (fadeTl) { fadeTl.kill(); fadeTl = null; }
      pendingFn = null;
      if (entranceTl && entranceTl.isActive()) { entranceTl.progress(1); entranceTl = null; }
      fn(); fadeIn(); return;
    }
    transLast = k;
    if (fadeTl) { fadeTl.kill(); fadeTl = null; pendingFn = null; fn(); after(k); return; }
    if (entranceTl && entranceTl.isActive()) { pendingFn = null; entranceTl.progress(1); entranceTl = null; }
    const shell = $('#root') && $('#root').firstElementChild;
    if (!shell) { fn(); after(k); return; }
    fadeTl = gsap.to(shell, {
      opacity: 0, duration: .2, ease: 'power2.in',
      onComplete() {
        fadeTl = null;
        const run = pendingFn || fn; pendingFn = null;
        run(); after(k);
      }
    });
  }
  function after(k) { fadeIn(); if (k === 'login') loginEntrance(); }

  /* ---------- 首屏 / 换页入场编排：侧栏 → 顶栏 → KPI → 主面板，总时长 ≤0.9s ---------- */
  let entranceEls = [];
  function addFrom(tl, pos, sel, vars) {
    const els = $$(sel);
    if (!els.length) return;
    track(els); entranceEls = entranceEls.concat(els);
    tl.from(els, vars, pos);
  }
  function entrance() {
    entranceEls = [];
    entranceTl = gsap.timeline({
      defaults: { ease: 'power2.out' },
      onComplete() {
        entranceTl = null;
        if (entranceEls.length) gsap.set(entranceEls, { clearProps: 'opacity,transform' });
        entranceEls = [];
        bindHover();
        if (pendingFn) { const p = pendingFn; pendingFn = null; p(); }
      }
    });
    const tl = entranceTl;
    addFrom(tl, 0, '.sidebar', { opacity: 0, y: 16, duration: .38 });
    addFrom(tl, .06, '.topbar', { opacity: 0, y: 16, duration: .38 });
    addFrom(tl, .12, '.pagehead,.app-context,.tourbar', { opacity: 0, y: 16, duration: .4, stagger: .05 });
    addFrom(tl, .16, '.kpis .kpi', { opacity: 0, y: 16, duration: .42, stagger: .06 });
    addFrom(tl, .26, '#main-content .panel,.app-content > :not(.panel)', {
      opacity: 0, y: 16, duration: .4, stagger: { amount: .2 }
    });
    addFrom(tl, .52, '.app-nav,.bottom-note', { opacity: 0, duration: .34 });
  }

  /* ---------- 登录页入场：品牌舞台 → 守护网络 → 控制台，总时长 ≤1.1s ---------- */
  function loginEntrance() {
    if (!ok()) return;
    const sel = '.login-story .brand,.login-story .eyebrow,.login-story p,.story-foot div,.guardian-visual,.login-form > :not(.demo-roles),.demo-roles .role-card';
    const els = $$(sel);
    if (!els.length) return;
    try {
      const tl = gsap.timeline({
        defaults: { ease: 'power2.out' },
        onComplete() { gsap.set(els, { clearProps: 'opacity,transform' }); }
      });
      tl.fromTo('.login-story .brand,.login-story .eyebrow,.login-story p',
        { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: .42, stagger: .05 }, 0)
        .fromTo('.guardian-visual',
          { opacity: 0, scale: .94 }, { opacity: .74, scale: 1, duration: .55, ease: 'power2.out' }, .08)
        .fromTo('.story-foot div',
          { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: .34, stagger: .055 }, .2)
        .fromTo('.login-form > :not(.demo-roles)',
          { opacity: 0, x: 18 }, { opacity: 1, x: 0, duration: .42, stagger: .04 }, .14)
        .fromTo('.demo-roles .role-card',
          { opacity: 0, y: 12, scale: .96 }, { opacity: 1, y: 0, scale: 1, duration: .36, ease: 'back.out(1.35)', stagger: .05 }, .42);
    } catch (e) {
      gsap.set(els, { clearProps: 'opacity,transform' });
    }
  }

  /* ---------- KPI 数字滚动：0→目标值，0.8s expo.out，进入视口才触发 ---------- */
  function countGsap(el) {
    const end = Number(el.dataset.count) || 0, t = el.firstChild;
    if (!t || t.nodeType !== 3) return;
    const o = { v: 0 };
    gsap.to(o, {
      v: end, duration: .8, ease: 'expo.out',
      onUpdate() { t.nodeValue = String(Math.round(o.v)).padStart(2, '0'); }
    });
  }
  function countups() {
    $$('#main-content .number[data-count]').forEach(el => {
      if (window.ScrollTrigger) {
        armTriggers.push(ScrollTrigger.create({
          trigger: el, start: 'top 92%', once: true, onEnter: () => countGsap(el)
        }));
      } else countGsap(el);
    });
  }

  /* ---------- 列表 / 网格波纹入场（表格行用 power1.out，其余 back.out） ---------- */
  function wave(els, ease, stagger, rowMode) {
    gsap.set(els, rowMode ? { opacity: 0, y: 8 } : { opacity: 0, scale: .94 });
    track(els);
    const show = tg => gsap.to(tg, Object.assign(
      { opacity: 1, duration: rowMode ? .4 : .45, ease, stagger, clearProps: 'opacity,transform' },
      rowMode ? { y: 0 } : { scale: 1 }
    ));
    if (window.ScrollTrigger) {
      ScrollTrigger.batch(els, { start: 'top 94%', once: true, onEnter: show });
      setTimeout(() => els.forEach(el => {
        if (el.isConnected && el.style.opacity === '0') {
          gsap.to(el, { opacity: 1, y: 0, scale: 1, duration: .3, clearProps: 'opacity,transform' });
        }
      }), 4000);
    } else show(els);
  }
  function ripples() {
    const rows = $$('#main-content tbody tr');
    const list = $$('#main-content .attention,#main-content .strip-person,#main-content .app-tile,#main-content .audit,#modal .notification-row');
    if (list.length) wave(list, 'back.out(1.4)', { each: .05, grid: 'auto', from: 'start' }, false);
    if (rows.length) wave(rows, 'power1.out', { each: .03 }, true);
  }

  /* ---------- 图表绘制：折线 stroke-dashoffset 描画 1s；柱状 scaleY 0 起，stagger 0.05s ---------- */
  /* 柱子原点：每根柱底中心（SVG 绝对用户坐标）。GSAP 对 SVG 会把 origin 烘进 matrix，
     配合 care.css 中 .gsap-motion 下的 view-box 坐标系，柱子才能真正"从底部长出" */
  const barOrigin = (i, t) => (+t.getAttribute('x') + +t.getAttribute('width') / 2) + ' ' +
    (+t.getAttribute('y') + +t.getAttribute('height'));
  function drawCharts(bars) {
    if (bars.length) {
      gsap.fromTo(bars, { scaleY: 0, svgOrigin: barOrigin }, {
        scaleY: 1, svgOrigin: barOrigin, duration: .5, stagger: .05, ease: 'power2.out',
        onComplete() { bars.forEach(b => b.classList.add('grown')); }
      });
    }
    $$('#main-content .spark').forEach(svg => {
      const ps = svg.querySelectorAll('path');
      if (ps.length < 2) return;
      const line = ps[1];
      line.setAttribute('pathLength', '1');
      gsap.fromTo(line, { strokeDasharray: 1, strokeDashoffset: 1 },
        { strokeDashoffset: 0, duration: 1, ease: 'power2.out' });
      gsap.fromTo(ps[0], { opacity: 0 }, { opacity: 1, duration: .7, delay: .15 });
      const dot = svg.querySelector('circle');
      if (dot) gsap.fromTo(dot, { opacity: 0 }, { opacity: 1, duration: .3, delay: .75 });
    });
  }

  /* ---------- 卡片悬停：gsap.quickTo 复用同一 tween，离开必须反向复位 ---------- */
  function bindHover() {
    if (!fine()) return;
    $$('.panel,.kpi,.app-tile').forEach(el => {
      if (hoverBound.has(el)) return;
      hoverBound.add(el);
      const yTo = gsap.quickTo(el, 'y', { duration: .25, ease: 'power2.out', overwrite: 'auto' });
      const sTo = gsap.quickTo(el, 'scale', { duration: .25, ease: 'power2.out', overwrite: 'auto' });
      el.addEventListener('mouseenter', () => { yTo(-4); sTo(1.015); });
      el.addEventListener('mouseleave', () => { yTo(0); sTo(1); });
    });
  }

  /* ---------- 循环光圈：视口外暂停 ---------- */
  function observeLoops() {
    if (!('IntersectionObserver' in window)) return;
    if (!loopObs) {
      loopObs = new IntersectionObserver(
        es => es.forEach(e => e.target.classList.toggle('loop-off', !e.isIntersecting)),
        { rootMargin: '20px' }
      );
    } else loopObs.disconnect();
    $$('.mapmarker.is-here .avatar,.sos-wrap,.orb').forEach(el => loopObs.observe(el));
  }

  /* ---------- 统一入口：由 care.js 的 armMotion 调用 ---------- */
  function arm(key) {
    if (!ok() || !$('#main-content')) return false;
    const fresh = key !== lastArmKey;
    lastArmKey = key;
    try {
      armTriggers.forEach(t => t.kill());
      armTriggers = []; hidden = [];
      const bars = $$('#main-content .chart .bar');
      const ac = $('.app-content');
      if (ac && typeof S !== 'undefined' && S.tab) ac.classList.add('tabin');
      const cm = $('.chatmessages');
      if (cm) {
        const n = typeof S !== 'undefined' ? S.messages.length : 0;
        if (n !== chatCount) cm.classList.add('fresh');
        chatCount = n;
      }
      if (fresh) {
        entrance();
        countups();
        ripples();
        drawCharts(bars);
      } else {
        if (bars.length) gsap.set(bars, { scaleY: 1, svgOrigin: barOrigin });
        bindHover();
      }
      observeLoops();
      if (window.ScrollTrigger) ScrollTrigger.refresh();
      return true;
    } catch (e) {
      rescue();
      return true;
    }
  }

  /* ---------- 安装：接管页面切换过渡（GSAP 缺失或减弱动效时不安装） ---------- */
  function install() {
    if (installed || !ok()) return;
    installed = true;
    document.documentElement.classList.add('gsap-motion');
    ['render', 'loginPage'].forEach(name => {
      const orig = window[name];
      if (typeof orig !== 'function') return;
      window[name] = function () { return trans(orig); };
    });
    document.addEventListener('visibilitychange', () => {
      document.documentElement.classList.toggle('tab-hidden', document.hidden);
    });
    /* 首屏直渲兜底：care.js 在 motion.js 加载前已同步渲染登录页（未经过 trans），
       此处补一次登录入场；有令牌时 #root 仍为 .boot，选择器不命中即跳过 */
    if ($('.login')) loginEntrance();
  }

  window.CareMotion = { arm, install };
  install();
})();
