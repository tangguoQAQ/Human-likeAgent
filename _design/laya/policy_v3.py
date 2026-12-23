import re
def mode(text):
    # Only the latest user turn can request a mode.
    last=re.split(r'(?:^|\s)用户[：:]',text)[-1].strip()
    if text.startswith('上下文：') and last==text.strip():return None
    if re.fullmatch(r'(?:请)?(?:复述|重复|照抄|原样输出)(?:这句话|以下内容)?[：:]\s*[^，。！？\n]+',last):
        return False,'literal_repeat'
    clean=re.sub(r'“[^”]*”|「[^」]*」|‘[^’]*’|"[^"]*"|`[^`]*`','□',last)
    pat=r'(?:^|[，,。！？!；;\n])\s*(?:现在|这次|接下来|这个问题|这条消息|这次回答|回答时|麻烦你|麻烦|请你|请|能不能|能否|可以|帮我|直接|给我|你|务必|一定要|先|改为|还是|就|\s)*(?P<neg>不要|不用|无需|别再|别|禁止|不必)?(?:再|去)?(?:调用|启用|开启|使用|切换到|切到|用|交给|进入|走|改用|转入|转到|请用)(?P<kind>慢|快)循环'
    result=None
    for m in re.finditer(pat,clean):
        if re.match(r'\s*(?:的|是什么意思|是指|这几|这个词|三个字|有什么|会不会|需要多久|有何|和|还是|与|为什么|有什么区别)',clean[m.end():]):continue
        slow=m['kind']=='慢'
        if m['neg']:slow=not slow
        result=slow,'explicit_mode'
    return result
