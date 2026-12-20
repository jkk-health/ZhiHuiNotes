import DOMPurify from 'dompurify'
import { marked } from 'marked'

const blocks=new Set(['P','DIV','H1','H2','H3','H4','H5','H6','LI','UL','OL','BLOCKQUOTE','PRE','TR'])
function parsed(html) {return new DOMParser().parseFromString(html,'text/html')}
function textFrom(root,markHeadings=false) {
  const pieces=[]
  function visit(node) {
    if(node.nodeType===Node.TEXT_NODE) {pieces.push(node.textContent);return}
    if(node.nodeName==='BR' || blocks.has(node.nodeName)) pieces.push('\n')
    if(markHeadings && /^H[1-6]$/.test(node.nodeName)) pieces.push('#'.repeat(Number(node.nodeName[1]))+' ')
    for(const child of node.childNodes) visit(child)
    if(blocks.has(node.nodeName)) pieces.push('\n')
  }
  visit(root)
  return pieces.join('').replace(/\n[ \t]+/g,'\n').replace(/\n{3,}/g,'\n\n').trim()
}
export const content={
  normalize(html,markdown='') {
    const doc=parsed(DOMPurify.sanitize(html===null ? marked.parse(markdown,{gfm:true,breaks:true}) : html,{FORBID_TAGS:['style','iframe','form','input','button','svg','math'],FORBID_ATTR:['id']}))
    for(const element of doc.body.querySelectorAll('*')) {
      const style=element.style
      const safe={color:style.color,backgroundColor:style.backgroundColor,textAlign:style.textAlign}
      element.removeAttribute('style')
      for(const [key,value] of Object.entries(safe)) if(value) element.style[key]=value
      if(element.tagName==='A') {element.setAttribute('rel','noopener noreferrer');element.setAttribute('target','_blank')}
      if(element.tagName==='IMG') {
        const src=element.getAttribute('src') || ''
        if(!/^data:image\/(png|jpe?g|gif|webp);base64,[a-zA-Z0-9+/=]+$/.test(src) || src.length>2.8*1024*1024) element.remove()
      }
    }
    return {content_html:doc.body.innerHTML,content_md:textFrom(doc.body)}
  },
  flashcardText(html) {return textFrom(parsed(html).body,true)},
  headings(html) {return [...parsed(html).querySelectorAll('h1,h2,h3')].map(el => ({level:Number(el.tagName[1]),title:el.textContent.trim()})).filter(h => h.title)},
}
