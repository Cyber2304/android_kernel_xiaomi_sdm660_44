c=open('nomount.c').read()
O='#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 7, 0)\n'
def rep(a,b):
    global c
    assert a in c,a
    c=c.replace(a,b,1)
# rename / rename2
i=c.index('static int nm_hijacked_rename('); j=c.index('\n}\n',i)+3
new=c[i:j]
c=c[:i]+O+'''static int nm_rename_check(struct dentry *old_dentry, struct dentry *new_dentry)
{
    struct inode *old_inode = d_inode(old_dentry), *new_inode = d_inode(new_dentry);
    return ((old_inode && nm_inode_is_virtual(old_inode)) || (new_inode && nm_inode_is_virtual(new_inode))) ? -EPERM : 0;
}
static int nm_hijacked_rename(struct inode *old_dir, struct dentry *old_dentry,
                              struct inode *new_dir, struct dentry *new_dentry)
{
    const struct inode_operations *iop = nm_get_real_iop(old_dir);
    if (nm_rename_check(old_dentry, new_dentry) || !iop || !iop->rename) return -EPERM;
    return iop->rename(old_dir, old_dentry, new_dir, new_dentry);
}
static int nm_hijacked_rename2(struct inode *old_dir, struct dentry *old_dentry,
                               struct inode *new_dir, struct dentry *new_dentry, unsigned int flags)
{
    const struct inode_operations *iop = nm_get_real_iop(old_dir);
    if (nm_rename_check(old_dentry, new_dentry) || !iop || !iop->rename2) return -EPERM;
    return iop->rename2(old_dir, old_dentry, new_dir, new_dentry, flags);
}
#else
'''+new+'#endif\n'+c[j:]
rep('        ops->fake_iop.rename = nm_hijacked_rename;\n',O+'        if (iop->rename) ops->fake_iop.rename = nm_hijacked_rename;\n        if (iop->rename2) ops->fake_iop.rename2 = nm_hijacked_rename2;\n#else\n        ops->fake_iop.rename = nm_hijacked_rename;\n#endif\n')
# xattr
i=c.index('static int nm_xattr_get('); j=c.index('/** Superblock hooks **/',i)
old=c[i:j]
c=c[:i]+O+'''static int nm_xattr_get(const struct xattr_handler *handler, struct dentry *dentry,
                        const char *name, void *buffer, size_t size)
{
    struct nm_xattr_proxy *proxy = container_of(handler, struct nm_xattr_proxy, fake);
    struct inode *inode = d_inode(dentry);
    if (nm_inode_is_virtual(inode)) {
        struct nm_inode_info *info = inode->i_private;
        if (unlikely(!info || !info->r_path.dentry)) return -ENODATA;
        if (!info->r_inode->i_op->getxattr) return -EOPNOTSUPP;
        return info->r_inode->i_op->getxattr(info->r_path.dentry, xattr_full_name(handler, name), buffer, size);
    }
    return proxy->orig->get(proxy->orig, dentry, name, buffer, size);
}
static int nm_xattr_set(const struct xattr_handler *handler, struct dentry *dentry,
                        const char *name, const void *buffer, size_t size, int flags)
{
    struct nm_xattr_proxy *proxy = container_of(handler, struct nm_xattr_proxy, fake);
    struct inode *inode = d_inode(dentry);
    if (nm_inode_is_virtual(inode)) {
        struct nm_inode_info *info = inode->i_private;
        const char *full_name;
        if (unlikely(!info || !info->r_path.dentry)) return -ENODATA;
        if (sb_rdonly(info->r_inode->i_sb)) return -EROFS;
        full_name = xattr_full_name(handler, name);
        if (buffer) return vfs_setxattr(info->r_path.dentry, full_name, buffer, size, flags);
        return vfs_removexattr(info->r_path.dentry, full_name);
    }
    return proxy->orig->set(proxy->orig, dentry, name, buffer, size, flags);
}
#else
'''+old+'#endif\n\n'+c[j:]
open('nomount.c','w').write(c)
