// Shared rendering for attached photos and still previews of videos/GIFs.
function renderPostMedia(post) {
  const gallery = document.createElement('div');
  gallery.className = 'post-media';
  for (const item of post.media || []) {
    const source = item.type === 'photo' ? item.url : item.preview_image_url;
    if (!source || !/^https:\/\/pbs\.twimg\.com\//.test(source)) continue;
    const figure = document.createElement('figure');
    const link = document.createElement('a');
    link.href = source; link.target = '_blank'; link.rel = 'noopener noreferrer';
    link.setAttribute('aria-label', 'Abrir imagem em tamanho original');
    const image = document.createElement('img');
    image.src = source; image.alt = item.alt_text || 'Imagem anexada à publicação';
    image.loading = 'eager'; image.decoding = 'async'; image.referrerPolicy = 'no-referrer';
    image.onerror = () => {
      const fallback = document.createElement('span');
      fallback.className = 'media-fallback'; fallback.textContent = 'Imagem indisponível no X';
      link.replaceWith(fallback);
    };
    link.append(image); figure.append(link);
    if (item.type !== 'photo') {
      const caption = document.createElement('figcaption');
      caption.textContent = 'Prévia estática de ' + (item.type === 'animated_gif' ? 'GIF' : 'vídeo');
      figure.append(caption);
    }
    gallery.append(figure);
  }
  gallery.classList.toggle('multiple', gallery.childElementCount > 1);
  return gallery;
}
