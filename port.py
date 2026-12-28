import re
h=open('nomount.h').read(); c=open('nomount.c').read()
def rep(s,a,b,n=1):
    assert s.count(a)>=1,a
    return s.replace(a,b,n)
compat='''#include <linux/version.h>
#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 7, 0)
#include <linux/compat.h>
#include <linux/namei.h>
#include <linux/xattr.h>
#define in_compat_syscall() is_compat_task()
static inline struct dentry *nm_lookup_locked_44(const char *name, struct dentry *dir, int len)
{
    struct dentry *d;
    mutex_lock(&d_inode(dir)->i_mutex);
    d = lookup_one_len(name, dir, len);
    mutex_unlock(&d_inode(dir)->i_mutex);
    return d;
}
#endif
'''
h=rep(h,'/*\n * NoMount VFS Offset Protocol' if '/*\n * NoMount VFS Offset Protocol' in h else 'static inline bool nm_is_virtual_pos', compat+('/*\n * NoMount VFS Offset Protocol' if '/*\n * NoMount VFS Offset Protocol' in h else 'static inline bool nm_is_virtual_pos'))
h=rep(h,'# define nm_lookup_one_len_unlocked lookup_one_len_unlocked','''# if LINUX_VERSION_CODE < KERNEL_VERSION(4, 7, 0)
#  define nm_lookup_one_len_unlocked nm_lookup_locked_44
# else
#  define nm_lookup_one_len_unlocked lookup_one_len_unlocked
# endif''')
G='#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 7, 0)\n'
h=rep(h,'    if (fop->iterate_shared)\n        return fop->iterate_shared(file, ctx);\n#if LINUX_VERSION_CODE < KERNEL_VERSION(6, 6, 0)\n    else if (fop->iterate)',G+'    if (fop->iterate_shared)\n        return fop->iterate_shared(file, ctx);\n#endif\n#if LINUX_VERSION_CODE < KERNEL_VERSION(6, 6, 0)\n    if (fop->iterate)')
h=rep(h,'    if (fop->iterate_shared == nm_hijacked_iterate_dir)\n        return container_of(fop, struct nm_dir_ops, fake_fop);\n',G+'    if (fop->iterate_shared == nm_hijacked_iterate_dir)\n        return container_of(fop, struct nm_dir_ops, fake_fop);\n#endif\n')
# readdir pada file asli harus memegang i_mutex di 4.4
helper='''static int nm_iterate_real(struct file *real_file, struct dir_context *ctx,
                           const struct file_operations *fop, bool locked)
{
#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 7, 0)
    int res;
    if (!locked) mutex_lock(&file_inode(real_file)->i_mutex);
    res = nm_call_iterate(real_file, ctx, fop);
    if (!locked) mutex_unlock(&file_inode(real_file)->i_mutex);
    return res;
#else
    return nm_call_iterate(real_file, ctx, fop);
#endif
}

'''
i=c.index('static int nm_iterate_view('); j=c.index('emit_virtual:\n    if (likely',i)
body=re.sub(r'nm_call_iterate\(real_file, ([^;]*?), fop\)',r'nm_iterate_real(real_file, \1, fop, native_view)',c[i:j])
c=c[:i]+helper+body+c[j:]
c=rep(c,'file_write_and_wait_range(file, start, end)','filemap_write_and_wait_range(file->f_mapping, start, end)')
# symlink
i=c.index('static const char *nm_get_link('); j=c.index('/** Directory operations **/',i)
c=c[:i]+G.replace('>=','<')+'''static const char *nm_follow_link(struct dentry *dentry, void **cookie)
{
    struct nm_inode_info *info;
    struct inode *real_inode;
    if (!dentry) return ERR_PTR(-ECHILD);
    info = d_inode(dentry)->i_private;
    if (unlikely(!info || !info->r_path.dentry)) return ERR_PTR(-ENOENT);
    real_inode = info->r_inode;
    if (unlikely(!real_inode || !real_inode->i_nlink)) return ERR_PTR(-EINVAL);
    if (real_inode->i_link) return real_inode->i_link;
    if (real_inode->i_op->follow_link)
        return real_inode->i_op->follow_link(info->r_path.dentry, cookie);
    return ERR_PTR(-EINVAL);
}
static void nm_put_link(struct inode *inode, void *cookie)
{
    struct nm_inode_info *info = inode->i_private;
    if (info && info->r_inode && info->r_inode->i_op->put_link)
        info->r_inode->i_op->put_link(info->r_inode, cookie);
}
#else
'''+c[i:j]+'#endif\n\n'+c[j:]
c=rep(c,'    .get_link = nm_get_link,\n','#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 7, 0)\n    .readlink = generic_readlink,\n    .follow_link = nm_follow_link,\n    .put_link = nm_put_link,\n#else\n    .get_link = nm_get_link,\n#endif\n')
c=rep(c,'    .iterate_shared = nm_dir_iterate_dir,\n',G+'    .iterate_shared = nm_dir_iterate_dir,\n#endif\n')
c=rep(c,'bool iterate = fop && (fop->iterate_shared\n#if LINUX_VERSION_CODE < KERNEL_VERSION(6, 6, 0)\n        || fop->iterate\n#endif\n    );',G+'    bool iterate = fop && (fop->iterate_shared || fop->iterate);\n#else\n    bool iterate = fop && fop->iterate;\n#endif')
c=rep(c,'        if (fop->iterate_shared) ops->fake_fop.iterate_shared = nm_hijacked_iterate_dir;\n',G+'        if (fop->iterate_shared) ops->fake_fop.iterate_shared = nm_hijacked_iterate_dir;\n#endif\n')
open('nomount.h','w').write(h); open('nomount.c','w').write(c)
