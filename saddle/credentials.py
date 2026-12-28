"""Windows user credential store, with an environment fallback for other platforms."""
import getpass
import os

TARGET = "Saddle/DeepSeek/api.deepseek.com"


def save():
    import win32cred as cred
    key = getpass.getpass("DeepSeek API key: ").strip()
    if not key.startswith("sk-") or not key.isascii():
        raise ValueError("Invalid DeepSeek key")
    cred.CredWrite(dict(Type=cred.CRED_TYPE_GENERIC,TargetName=TARGET,
                       UserName="Saddle",CredentialBlob=key,
                       Persist=cred.CRED_PERSIST_LOCAL_MACHINE),0)
    print("Saved in Windows Credential Manager")


def read():
    if os.getenv("DEEPSEEK_API_KEY"):
        return os.environ["DEEPSEEK_API_KEY"]
    try:
        import win32cred as cred
        blob=cred.CredRead(TARGET,cred.CRED_TYPE_GENERIC)["CredentialBlob"]
        return blob if isinstance(blob,str) else blob.decode("utf-16-le")
    except Exception as exc:
        raise ValueError("请设置 DEEPSEEK_API_KEY 或执行 python -m saddle.credentials") from exc


if __name__=="__main__":
    save()
