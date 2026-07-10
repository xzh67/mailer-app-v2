// Mailer app JavaScript

document.addEventListener('DOMContentLoaded', function() {
    // HTML模式切换
    const toggleHtml = document.getElementById('toggle-html');
    const isHtml = document.getElementById('is_html');
    if (toggleHtml && isHtml) {
        toggleHtml.addEventListener('click', function() {
            isHtml.checked = !isHtml.checked;
            toggleHtml.textContent = isHtml.checked ? '纯文本模式' : 'HTML模式';
            toggleHtml.classList.toggle('btn-info', isHtml.checked);
        });
    }

    // 自动消失的alert
    document.querySelectorAll('.alert-success').forEach(function(el) {
        setTimeout(function() {
            el.style.transition = 'opacity 0.5s';
            el.style.opacity = '0';
            setTimeout(() => el.remove(), 500);
        }, 3000);
    });
});
