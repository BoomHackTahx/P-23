"""Jeu de démonstration multilingue : crée une collection publique « demo » et indexe
quelques documents (fr, en, mg, es, ar). Usage : python -m scripts.seed"""
from app.db import SessionLocal, init_db
from app.models import Collection
from app.services.indexing import index_document
from app.services.ingest import get_or_create_collection, ingest_bytes

DOCS = [
    ("password-reset-guide.md", "support", """# Password reset guide

If you forgot your password, open the login page and click "Forgot password". Enter the email address
linked to your account. You will receive a reset link valid for 30 minutes.

Choose a new password of at least 12 characters, mixing letters, digits and symbols. For security reasons
you cannot reuse one of your last five passwords. If you do not receive the email, check your spam folder
or contact the IT helpdesk."""),
    ("politique-conges.md", "rh", """# Politique de congés payés

Chaque salarié acquiert 2,5 jours ouvrables de congés payés par mois de travail effectif, soit 30 jours
par an. Les demandes de congés doivent être déposées dans l'outil RH au moins quatre semaines à l'avance
pour les absences de plus d'une semaine.

Le responsable hiérarchique valide ou refuse la demande sous cinq jours ouvrés. Les congés non pris au
31 mai peuvent être reportés dans la limite de cinq jours, après accord de la direction."""),
    ("fisorohana-tazomoka.md", "sante", """# Fisorohana ny tazomoka

Ny tazomoka dia aretina entin'ny moka. Mba hisorohana azy dia tokony hatory ao anaty lay misy fanafody
isan'alina ny olona rehetra, indrindra ny ankizy sy ny vehivavy bevohoka.

Esory ny rano mitoetra manodidina ny trano satria eo no miteraka ny moka. Raha misy tazo, aretin'andoha
na fangovitana dia mandehana any amin'ny toeram-pitsaboana akaiky indrindra haingana."""),
    ("malaria-prevention.md", "sante", """# Malaria prevention

Malaria is transmitted by the bite of infected Anopheles mosquitoes. Sleeping every night under an
insecticide-treated bed net is the most effective protection, especially for children under five and
pregnant women.

Remove standing water around houses because mosquitoes breed there. Seek medical care quickly in case of
fever, headache or chills: early diagnosis and treatment save lives."""),
    ("solicitud-vacaciones.md", "rh", """# Cómo solicitar vacaciones

Las solicitudes de vacaciones se registran en la herramienta de recursos humanos. Para ausencias de más
de una semana, la solicitud debe enviarse con al menos cuatro semanas de antelación.

El responsable aprueba o rechaza la solicitud en un plazo de cinco días hábiles. Los días no utilizados
pueden trasladarse al año siguiente con un máximo de cinco días."""),
    ("cultivation-riz.md", "agriculture", """# Culture du riz irrigué sur les hautes terres

Le repiquage se fait lorsque les plants ont environ trois semaines. Un espacement de 25 cm entre les
plants améliore le tallage et réduit les maladies. Le système de riziculture intensive (SRI) recommande
de repiquer un seul plant par poquet.

Maintenez une lame d'eau peu profonde et alternez les phases d'irrigation et d'assèchement. Le
désherbage régulier, au moins trois fois, augmente sensiblement le rendement."""),
    ("fambolena-vary.md", "agriculture", """# Fambolena vary amin'ny tanety avo

Ny famindrana ny zana-bary dia atao rehefa telo herinandro eo ho eo ny zana-bary. Ny elanelana 25 cm
eo amin'ny zana-bary tsirairay dia manatsara ny fitomboany. Ny SRI dia manoro hevitra ny hamindra
zana-bary iray isaky ny lavaka.

Tazomy ho kely ny rano ao an-tanimbary ary ataovy mifandimby ny fanondrahana sy ny fanamainana. Ny
fanesorana ahitra matetika dia mampitombo ny vokatra."""),
    ("invoice-approval.md", "finance", """# Supplier invoice approval process

Every supplier invoice must reference a purchase order number. Invoices are scanned and registered by
the accounting team within two business days.

Invoices below 5,000 EUR are approved by the budget owner. Above that amount, a second approval from the
finance director is required. Approved invoices are paid on the next payment run, every Tuesday and
Friday."""),
    ("كلمة-المرور.md", "support", """# استعادة كلمة المرور

إذا نسيت كلمة المرور، افتح صفحة تسجيل الدخول واضغط على "نسيت كلمة المرور". أدخل عنوان البريد الإلكتروني
المرتبط بحسابك وستصلك رسالة تحتوي على رابط صالح لمدة ثلاثين دقيقة.

اختر كلمة مرور جديدة لا تقل عن اثني عشر حرفاً تجمع بين الحروف والأرقام والرموز. إذا لم تصلك الرسالة،
تحقق من مجلد البريد غير المرغوب فيه أو اتصل بفريق الدعم الفني."""),
]


def main():
    init_db()
    with SessionLocal() as db:
        col = get_or_create_collection(db, "demo")
        col.publique = True
        col.description = "Documents de démonstration multilingues"
        db.commit()
        for name, cat, content in DOCS:
            doc, to_index = ingest_bytes(db, content.encode(), name, collection_id=col.id, category=cat)
            if to_index or doc.statut != "indexe":
                index_document(db, doc.id)
            db.refresh(doc)
            print(f"{doc.statut:8} {doc.langue or '?':3} {doc.nb_passages:3} passages  {doc.titre}")
        print("Collection :", db.get(Collection, col.id).nom)


if __name__ == "__main__":
    main()
