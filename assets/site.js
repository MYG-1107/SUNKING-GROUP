(function(){
  'use strict';
  const toggle=document.querySelector('.menu-toggle');
  const nav=document.querySelector('#primary-navigation');
  const groups=nav?Array.from(nav.querySelectorAll('.nav-group')):[];
  function closeDropdowns(except){
    groups.forEach(function(group){if(group!==except) group.removeAttribute('open');});
  }
  function closeMenu(restoreFocus){
    if(!toggle||!nav) return;
    nav.classList.remove('is-open');
    closeDropdowns();
    toggle.setAttribute('aria-expanded','false');
    toggle.setAttribute('aria-label','Open navigation menu');
    toggle.innerHTML='<span aria-hidden="true">☰</span><span class="menu-toggle-label">Menu</span>';
    if(restoreFocus) toggle.focus();
  }
  if(toggle&&nav){
    toggle.addEventListener('click',function(){
      const open=nav.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded',String(open));
      toggle.setAttribute('aria-label',open?'Close navigation menu':'Open navigation menu');
      toggle.innerHTML=open?'<span aria-hidden="true">✕</span><span class="menu-toggle-label">Close</span>':'<span aria-hidden="true">☰</span><span class="menu-toggle-label">Menu</span>';
      if(open){
        const firstLink=nav.querySelector(':scope > a, :scope > .nav-group > summary');
        if(firstLink&&window.matchMedia('(max-width: 1080px)').matches) firstLink.focus();
      } else {
        closeDropdowns();
      }
    });
    nav.querySelectorAll('a').forEach(function(link){
      link.addEventListener('click',function(){closeMenu(false);});
    });
    document.addEventListener('keydown',function(event){
      if(event.key!=='Escape') return;
      const openGroup=groups.slice().reverse().find(function(group){return group.hasAttribute('open');});
      if(openGroup){
        openGroup.removeAttribute('open');
        const summary=openGroup.querySelector('summary');
        if(summary) summary.focus();
        return;
      }
      if(nav.classList.contains('is-open')) closeMenu(true);
    });
    document.addEventListener('click',function(event){
      if(nav.classList.contains('is-open')&&!nav.contains(event.target)&&!toggle.contains(event.target)){
        closeMenu(false);
        return;
      }
      groups.forEach(function(group){
        if(group.hasAttribute('open')&&!group.contains(event.target)) group.removeAttribute('open');
      });
    });
  }
  const year=document.querySelector('[data-year]');
  if(year) year.textContent=String(new Date().getFullYear());

  const params=new URLSearchParams(window.location.search);
  const form=document.querySelector('#contact-form');
  if(form){
    const interest=form.querySelector('#interest');
    const requestType=form.querySelector('#request-type');
    const messageField=form.querySelector('#message');
    const status=document.querySelector('#form-status');
    const interestParam=params.get('interest');
    const intent=params.get('intent')||'';
    const intentLabels={
      registration:'Programme registration enquiry',
      consultation:'Consultation request',
      training:'Training programme enquiry',
      research:'Research discussion',
      story:'Share a learner or client story',
      article:'Suggest an article topic'
    };
    const interestAliases={
      education:'Education and programmes',
      training:'Leadership and team training',
      'training and development':'Leadership and team training',
      consulting:'Business consulting',
      'business and management consulting':'Business consulting',
      research:'Research and publications',
      careers:'Careers and professional development',
      general:'General enquiry',
      'people and hr consulting':'People and HR consulting',
      'corporate training':'Corporate training'
    };
    if(interest&&interestParam){
      const requestedInterest=interestAliases[interestParam.trim().toLowerCase()]||interestParam.trim();
      const match=Array.from(interest.options).find(function(option){
        return option.text.trim().toLowerCase()===requestedInterest.toLowerCase();
      });
      if(match) interest.value=match.value;
    }
    if(requestType&&intentLabels[intent]) requestType.value=intentLabels[intent];
    if(messageField&&intent==='consultation') messageField.placeholder='Briefly describe the decision or challenge you would like to discuss and the best way to contact you.';
    if(messageField&&intent==='registration') messageField.placeholder='Tell us the programme you are interested in, your previous qualification and preferred study format.';
    if(messageField&&intent==='training') messageField.placeholder='Describe the audience, skills to develop, preferred format and likely timing for the training.';
    if(messageField&&intent==='research') messageField.placeholder='Describe the research topic, current stage and the type of academic information you are seeking.';
    if(status&&intent==='consultation') status.textContent='This is a consultation request, not a confirmed appointment. The team can reply to arrange a suitable time.';
    if(status&&intent==='registration') status.textContent='This is a programme information enquiry, not an application, admission offer or confirmation of eligibility.';
    if(status&&intent==='training') status.textContent='This is a training enquiry, not a confirmed booking. Availability, scope and fees must be agreed in writing.';
    if(status&&intent==='research') status.textContent='This is a research enquiry. Any supervision, review or academic service must be confirmed by the responsible provider.';
    if(status&&intent==='story') status.textContent='Story submissions are reviewed for factual accuracy and publication permission before anything is published.';
    if(status&&intent==='article') status.textContent='A topic suggestion is an editorial enquiry and does not guarantee publication.';
    form.addEventListener('submit',function(event){
      event.preventDefault();
      if(!form.reportValidity()) return;
      const data=new FormData(form);
      if(String(data.get('website')||'').trim()){
        if(status){status.classList.add('error');status.textContent='Unable to prepare this enquiry. Please reload the page and try again.';}
        return;
      }
      const name=String(data.get('name')||'').trim();
      const email=String(data.get('email')||'').trim();
      const phone=String(data.get('phone')||'').trim();
      const interestValue=String(data.get('interest')||'General enquiry').trim();
      const request=String(data.get('request_type')||'General information').trim();
      const message=String(data.get('message')||'').trim();
      const subject=encodeURIComponent('SUNKING GROUP enquiry: '+request+' — '+interestValue);
      const body=encodeURIComponent(
        'Hello SUNKING GROUP,\n\n'+
        'Name: '+name+'\n'+
        'Email: '+email+'\n'+
        'Phone: '+(phone||'Not provided')+'\n'+
        'Area of interest: '+interestValue+'\n'+
        'Request type: '+request+'\n\n'+
        'Message:\n'+message+'\n\n'+
        'Sent from https://sunkinggroup.org/contact/.'
      );
      if(status){
        status.classList.remove('error');
        status.textContent='Opening your email application. Review the draft and press Send to deliver it. If it does not open, email contact@sunkinggroup.org or call +91 70454 82108 (Mumbai, India) or +971 52 725 1786 (Dubai, UAE).';
      }
      window.location.href='mailto:contact@sunkinggroup.org?subject='+subject+'&body='+body;
    });
  }

  // Page-specific, openly licensed hero photography from Openverse.
  // The page's first hero keeps its authored copy; this script only adds rotating imagery.
  (function initialiseHeroImagery(){
    const main=document.querySelector('main');
    if(!main) return;

    const hero=Array.from(main.children).find(function(node){
      return node.matches('.hero-corporate, .page-hero') ||
        (node.tagName==='SECTION' && node.querySelector('h1'));
    });
    if(!hero) return;

    const heading=hero.querySelector('h1');
    const summary=hero.querySelector('p');
    const description=document.querySelector('meta[name="description"]');
    const customQuery=document.querySelector('meta[name="hero-image-query"]');
    const customAlt=document.querySelector('meta[name="hero-image-alt"]');

    const route=window.location.pathname
      .replace(/index\.html$/i,'')
      .replace(/\/+$/,'') || '/';
    const routeQueries={
      '/':'business leadership education corporate training professional team strategy meeting',
      '/about':'professional business organisation team collaboration office',
      '/education':'executive business education classroom adult learners university',
      '/programmes':'business school management education postgraduate learners seminar',
      '/programmes/ssbm-dba':'doctoral business administration executive doctorate academic research',
      '/training':'corporate training professional development workshop team learning',
      '/consulting':'business management consulting strategy planning professional meeting',
      '/leadership':'executive leadership organisational strategy senior management meeting',
      '/contact':'professional business consultation client meeting office',
      '/privacy':'business data privacy information security office laptop',
      '/terms':'business governance compliance professional documents meeting'
    };
    const headingText=heading?heading.textContent.trim():'';
    const summaryText=summary?summary.textContent.trim():'';
    const pageText=[headingText,summaryText,description?description.content:'',document.title]
      .join(' ').replace(/\s+/g,' ').trim();
    const query=((customQuery&&customQuery.content.trim())||routeQueries[route]||pageText||
      'professional business education training leadership team').slice(0,180);
    const fallbackAlt=((customAlt&&customAlt.content.trim())||headingText||
      'SUNKING GROUP business education, training and consulting').replace(/\s+/g,' ').trim().slice(0,180);
    const fallbackQuery='professional business education corporate training leadership team';
    const cacheKey='sunking-hero-openverse-v2:'+query.toLowerCase();
    const cacheDuration=7*24*60*60*1000;

    function safeUrl(value){
      if(!value||typeof value!=='string') return '';
      try{
        const parsed=new URL(value,window.location.href);
        return parsed.protocol==='https:'?parsed.href:'';
      }catch(error){return '';}
    }
    function cachedResults(){
      try{
        const cached=JSON.parse(window.localStorage.getItem(cacheKey)||'null');
        if(cached&&cached.savedAt&&Date.now()-cached.savedAt<cacheDuration&&Array.isArray(cached.results)){
          return cached.results;
        }
      }catch(error){}
      return null;
    }
    function saveResults(results){
      try{
        window.localStorage.setItem(cacheKey,JSON.stringify({savedAt:Date.now(),results:results}));
      }catch(error){}
    }
    function createLink(label,url){
      const href=safeUrl(url);
      if(!href) return document.createTextNode(label);
      const link=document.createElement('a');
      link.href=href;
      link.textContent=label;
      link.target='_blank';
      link.rel='noopener noreferrer';
      return link;
    }
    function renderSlides(items){
      const valid=(items||[]).filter(function(item){
        return item&&safeUrl(item.url||item.thumbnail)&&safeUrl(item.foreign_landing_url);
      }).slice(0,4);
      if(!valid.length) return false;

      const rotator=document.createElement('div');
      rotator.className='hero-image-rotator';
      rotator.setAttribute('aria-hidden','true');
      const credit=document.createElement('div');
      credit.className='hero-image-credit';
      credit.setAttribute('aria-label','Image attribution');
      const slides=[];

      valid.forEach(function(item,index){
        const slide=document.createElement('img');
        slide.className='hero-image-slide'+(index===0?' is-active':'');
        slide.src=safeUrl(item.url)||safeUrl(item.thumbnail);
        slide.alt=String(fallbackAlt||item.description||item.title||query)
          .replace(/\s+/g,' ').trim().slice(0,180);
        slide.loading=index===0?'eager':'lazy';
        slide.decoding='async';
        slide.fetchPriority=index===0?'high':'low';
        slide.referrerPolicy='no-referrer';
        rotator.appendChild(slide);
        slides.push(slide);
      });

      function showCredit(item){
        credit.replaceChildren();
        const creator=String(item.creator||'Open-licensed contributor').trim();
        const title=String(item.title||'Open-licensed photograph').trim().slice(0,72);
        const rawLicense=String(item.license||'').toLowerCase();
        const license=rawLicense==='cc0'?'CC0':rawLicense==='pdm'?'Public Domain Mark':
          rawLicense==='by'?'CC BY':rawLicense==='by-sa'?'CC BY-SA':
          rawLicense.toUpperCase()||'Open licence';
        credit.appendChild(document.createTextNode('Photo: '));
        if(item.creator_url){
          credit.appendChild(createLink(creator,item.creator_url));
        }else{
          credit.appendChild(document.createTextNode(creator));
        }
        credit.appendChild(document.createTextNode(' · '+title+' · '));
        credit.appendChild(createLink('Source',item.foreign_landing_url));
        if(item.license_url){
          credit.appendChild(document.createTextNode(' · '));
          credit.appendChild(createLink(license,item.license_url));
        }else{
          credit.appendChild(document.createTextNode(' · '+license));
        }
      }
      showCredit(valid[0]);
      hero.insertBefore(rotator,hero.firstChild);
      hero.appendChild(credit);
      hero.classList.add('has-hero-imagery');

      if(valid.length<2||window.matchMedia('(prefers-reduced-motion: reduce)').matches) return true;
      let current=0;
      let timer=null;
      function stop(){if(timer){window.clearInterval(timer);timer=null;}}
      function start(){
        if(timer||document.hidden) return;
        timer=window.setInterval(function(){
          slides[current].classList.remove('is-active');
          current=(current+1)%slides.length;
          slides[current].classList.add('is-active');
          showCredit(valid[current]);
        },7600);
      }
      hero.addEventListener('mouseenter',stop);
      hero.addEventListener('mouseleave',start);
      hero.addEventListener('focusin',stop);
      hero.addEventListener('focusout',start);
      document.addEventListener('visibilitychange',function(){
        if(document.hidden) stop(); else start();
      });
      start();
      return true;
    }
    function requestImages(searchQuery){
      const params=new URLSearchParams({
        q:searchQuery,
        license:'cc0,pdm,by,by-sa',
        license_type:'commercial',
        category:'photograph',
        aspect_ratio:'wide',
        size:'large',
        page_size:'4',
        mature:'false',
        filter_dead:'true'
      });
      const endpoint='https://api.openverse.org/v1/images/?'+params.toString();
      return window.fetch(endpoint,{
        method:'GET',
        mode:'cors',
        credentials:'omit',
        headers:{Accept:'application/json'}
      }).then(function(response){
        if(!response.ok) throw new Error('Openverse image search unavailable: '+response.status);
        return response.json();
      }).then(function(data){
        return Array.isArray(data.results)?data.results:[];
      });
    }

    const cached=cachedResults();
    if(cached&&renderSlides(cached)) return;

    requestImages(query).then(function(results){
      if(renderSlides(results)){
        saveResults(results);
        return;
      }
      if(query.toLowerCase()===fallbackQuery.toLowerCase()) return;
      return requestImages(fallbackQuery).then(function(fallbackResults){
        if(renderSlides(fallbackResults)) saveResults(fallbackResults);
      });
    }).catch(function(){
      // If Openverse is unavailable or rate-limits the request, keep the page usable.
    });
  })();

})();
