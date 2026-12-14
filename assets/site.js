(function(){
  'use strict';
  const toggle=document.querySelector('.menu-toggle');
  const nav=document.querySelector('#primary-navigation');

  function setMenuOpen(open,restoreFocus){
    if(!toggle||!nav) return;
    nav.classList.toggle('is-open',open);
    toggle.setAttribute('aria-expanded',String(open));
    toggle.setAttribute('aria-label',open?'Close navigation menu':'Open navigation menu');
    toggle.innerHTML=open
      ? '<span aria-hidden="true">✕</span><span class="menu-toggle-label">Close</span>'
      : '<span aria-hidden="true">☰</span><span class="menu-toggle-label">Menu</span>';
    if(restoreFocus) toggle.focus();
  }

  if(toggle&&nav){
    toggle.addEventListener('click',function(event){
      event.preventDefault();
      event.stopPropagation();
      const shouldOpen=toggle.getAttribute('aria-expanded')!=='true';
      setMenuOpen(shouldOpen,false);
    });

    nav.querySelectorAll('a').forEach(function(link){
      link.addEventListener('click',function(){
        setMenuOpen(false,false);
      });
    });

    document.addEventListener('keydown',function(event){
      if(event.key==='Escape'&&nav.classList.contains('is-open')){
        setMenuOpen(false,true);
      }
    });

    document.addEventListener('click',function(event){
      if(nav.classList.contains('is-open')&&
         !nav.contains(event.target)&&
         !toggle.contains(event.target)){
        setMenuOpen(false,false);
      }
    });

    window.addEventListener('resize',function(){
      if(window.matchMedia('(min-width: 1081px)').matches){
        setMenuOpen(false,false);
      }
    },{passive:true});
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

  // Page-specific Openverse imagery for the shared hero and individual blog articles.
  (function initialiseHeroImagery(){
    const main=document.querySelector('main');
    if(!main) return;

    const hero=Array.from(main.children).find(function(node){
      return node.matches('.hero-corporate, .page-hero') ||
        (node.tagName==='SECTION' && node.querySelector('h1'));
    });
    if(!hero) return;

    const article=document.querySelector('article.prose.content-prose');
    const heading=hero.querySelector('h1');
    const summary=hero.querySelector('p');
    const description=document.querySelector('meta[name="description"]');
    const keywords=document.querySelector('meta[name="keywords"]');
    const customQuery=document.querySelector('meta[name="hero-image-query"]');
    const customAlt=document.querySelector('meta[name="hero-image-alt"]');
    const ogType=document.querySelector('meta[property="og:type"]');
    const sectionMeta=document.querySelector('meta[property="article:section"]');
    const articleTags=Array.from(document.querySelectorAll('meta[property="article:tag"]'))
      .map(function(tag){return tag.content||'';}).join(' ');

    const isArticle=Boolean(article&&ogType&&ogType.content==='article');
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
    const articleContext=[
      sectionMeta?sectionMeta.content:'',
      articleTags,
      keywords?keywords.content:'',
      headingText,
      document.title
    ].join(' ').toLowerCase();

    function categoryImageQuery(){
      if(/research|literature review|methodolog|qualitative|quantitative|data management|postdoctoral|thesis|dissertation|research proposal/.test(articleContext)){
        return 'postgraduate researcher working with research papers laptop academic library university study';
      }
      if(/\bmba\b|\bdba\b|bachelor|admission|ssbm|business school|postgraduate programme|doctor of education/.test(articleContext)){
        return 'international business school postgraduate students management education classroom discussion';
      }
      if(/training|learning|trainer|facilitation|on-the-job|workshop|development course|learning transfer/.test(articleContext)){
        return 'corporate training professional development adult learners interactive workshop classroom';
      }
      if(/employee|workforce|human resources|\bhr\b|people management|leadership|coaching|mentoring|career|team|communication|culture|conflict|succession|engagement/.test(articleContext)){
        return 'professional colleagues people management leadership team discussion modern office';
      }
      if(/consult|business|strategy|portfolio|risk|operations|process|service|quality|scorecard|governance|continuity|stakeholder|organisation/.test(articleContext)){
        return 'business consultants and managers reviewing strategy process planning in modern office';
      }
      return 'professional business education training leadership team collaboration workplace';
    }

    const categoryQuery=isArticle?categoryImageQuery():'';
    const query=((customQuery&&customQuery.content.trim())||
      (isArticle?categoryQuery:(routeQueries[route]||pageText))||
      'professional business education training leadership team').slice(0,200);
    const fallbackAlt=((customAlt&&customAlt.content.trim())||headingText||
      'SUNKING GROUP business education, training and consulting')
      .replace(/\s+/g,' ').trim().slice(0,180);
    const fallbackQuery=isArticle?categoryQuery:
      'professional business education corporate training leadership team';
    const cacheKey='sunking-openverse-v3:'+query.toLowerCase();
    const cacheDuration=30*24*60*60*1000;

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
    function creditFor(item){
      const creator=String(item.creator||'Open-licensed contributor').trim();
      const title=String(item.title||'Open-licensed photograph').trim().slice(0,90);
      const rawLicense=String(item.license||'').toLowerCase();
      const license=rawLicense==='cc0'?'CC0':
        rawLicense==='pdm'?'Public Domain Mark':
        rawLicense==='by'?'CC BY':
        rawLicense==='by-sa'?'CC BY-SA':
        rawLicense.toUpperCase()||'Open licence';
      const caption=document.createElement('figcaption');
      caption.appendChild(document.createTextNode('Photo: '));
      if(item.creator_url){
        caption.appendChild(createLink(creator,item.creator_url));
      }else{
        caption.appendChild(document.createTextNode(creator));
      }
      caption.appendChild(document.createTextNode(' · '+title+' · '));
      caption.appendChild(createLink('Image source',item.foreign_landing_url));
      if(item.license_url){
        caption.appendChild(document.createTextNode(' · '));
        caption.appendChild(createLink(license,item.license_url));
      }else{
        caption.appendChild(document.createTextNode(' · '+license));
      }
      return caption;
    }
    function renderArticleImage(item){
      if(!article) return false;
      const imageUrl=safeUrl(item.url)||safeUrl(item.thumbnail);
      const sourceUrl=safeUrl(item.foreign_landing_url);
      if(!imageUrl||!sourceUrl) return false;

      // The shared Jekyll layout prints a visible Unsplash fallback immediately.
      // Replace it with the Openverse result only when the API returns a valid image.
      const figure=article.querySelector(':scope > .article-feature-image');
      if(!figure) return false;
      const image=figure.querySelector('img');
      if(!image) return false;

      image.src=imageUrl;
      image.alt=fallbackAlt;
      image.referrerPolicy='no-referrer';
      if(Number.isFinite(Number(item.width))&&Number(item.width)>0){
        image.width=Number(item.width);
      }
      if(Number.isFinite(Number(item.height))&&Number(item.height)>0){
        image.height=Number(item.height);
      }

      const oldCaption=figure.querySelector('figcaption');
      if(oldCaption) oldCaption.replaceWith(creditFor(item));
      else figure.appendChild(creditFor(item));
      return true;
    }
    function renderSlides(items){
      const valid=(items||[]).filter(function(item){
        return item&&safeUrl(item.url||item.thumbnail)&&safeUrl(item.foreign_landing_url);
      }).slice(0,4);
      if(!valid.length) return false;

      // Articles receive one prominent, stable image in the reading column.
      // Other pages retain the rotating first-section background treatment.
      if(isArticle) return renderArticleImage(valid[0]);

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
      if(fallbackQuery.toLowerCase()===query.toLowerCase()) return;
      return requestImages(fallbackQuery).then(function(fallbackResults){
        if(renderSlides(fallbackResults)) saveResults(fallbackResults);
      });
    }).catch(function(){
      // If Openverse is unavailable or rate-limits the request, keep the page usable.
    });
  })();

})();
