from datetime import datetime
from django import template
from django.utils import formats, timezone, translation

register = template.Library()


@register.filter
def local_timestamp(value, language):
    if not value:
        return ''
    with translation.override(language if language in ('en', 'ta', 'hi', 'te', 'ml', 'kn', 'bn', 'mr', 'gu') else 'en'):
        pattern = 'j F Y, H:i' if isinstance(value, datetime) else 'j F Y'
        return formats.date_format(timezone.template_localtime(value), pattern, use_l10n=True)

TAMIL = {
    'Mapping history': 'பொருத்த வரலாறு',
    'Receiving concepts without verified matches': 'சரிபார்த்த பொருத்தமில்லாத பெறும் கருத்துகள்',
    'Verified prerequisite': 'சரிபார்த்த முன்னறிவுத் தேவை', 'Reviewed comparison': 'மதிப்பாய்வு செய்த ஒப்பீடு',
    'Choose published curricula': 'வெளியிடப்பட்ட பாடத்திட்டங்களைத் தேர்ந்தெடுக்கவும்',
    'partial': 'பகுதியளவு', 'complete': 'முழுமை',
    'Curriculum coverage is partial. Missing mappings may reflect incomplete sources.': 'பாடத்திட்டத் தகவல் பகுதியளவு உள்ளது. பொருத்தமின்மை முழுமையற்ற ஆதாரங்களால் இருக்கலாம்.',
    'Source outcome': 'மூலக் கற்றல் விளைவு', 'Target outcome': 'இலக்குக் கற்றல் விளைவு',
    'low': 'குறைவு', 'ambiguous': 'தெளிவற்றது', 'review': 'மதிப்பாய்வு',
    'Choose matching outcome pairs': 'பொருந்தும் கற்றல் விளைவு இணைகளைத் தேர்ந்தெடுக்கவும்',
    'Invalid aliases': 'மாற்றுப் பெயர்கள் செல்லாது',
    'Choose a different target and provide a reason': 'வேறு இலக்கையும் காரணத்தையும் வழங்கவும்',
    'Choose published curricula and a receiving local grade': 'வெளியிடப்பட்ட பாடத்திட்டங்களையும் பெறும் வகுப்பையும் தேர்ந்தெடுக்கவும்',
    'Each concept needs a strand and cited outcomes': 'ஒவ்வொரு கருத்துக்கும் பிரிவும் ஆதாரமுள்ள கற்றல் விளைவுகளும் தேவை',
    'Each concept needs cited outcomes': 'ஒவ்வொரு கருத்துக்கும் ஆதாரமுள்ள கற்றல் விளைவுகள் தேவை',
    'Invalid or duplicate curriculum metadata': 'பாடத்திட்ட விவரம் செல்லாது அல்லது ஏற்கெனவே உள்ளது',
    'Invalid or duplicate source metadata': 'ஆதார விவரம் செல்லாது அல்லது ஏற்கெனவே உள்ளது',
    'Invalid prerequisite list': 'முன்னறிவுத் தேவைகளின் பட்டியல் செல்லாது',
    'Only an official draft can be published': 'அதிகாரப்பூர்வ வரைவை மட்டுமே வெளியிடலாம்',
    'Only pending corrections can be reviewed': 'நிலுவைத் திருத்தங்களை மட்டுமே மதிப்பாய்வு செய்யலாம்',
    'Only pending mappings can be annotated': 'நிலுவைப் பொருத்தங்களை மட்டுமே குறிக்கலாம்',
    'Prerequisite evidence is required': 'முன்னறிவுத் தேவைக்கான ஆதாரம் தேவை',
    'Provide a rationale and source evidence': 'காரணத்தையும் ஆதாரத்தையும் வழங்கவும்',
    'Provide between 1 and 200 concepts': '1 முதல் 200 கருத்துகளை வழங்கவும்',
    'Provide prerequisite evidence': 'முன்னறிவுத் தேவைக்கான ஆதாரத்தை வழங்கவும்',
    'Publish curriculum before proposing mappings': 'பொருத்தங்களை முன்மொழியும் முன் பாடத்திட்டத்தை வெளியிடவும்',
    'Record comparison evidence before verification': 'சரிபார்க்கும் முன் ஒப்பீட்டு ஆதாரத்தைப் பதிவு செய்யவும்',
    'Role required': 'அனுமதி தேவை',
    'Source and concepts are required': 'ஆதாரமும் கருத்துகளும் தேவை',
    'Use an approved official HTTPS source': 'அங்கீகரிக்கப்பட்ட அதிகாரப்பூர்வ HTTPS ஆதாரத்தைப் பயன்படுத்தவும்',
    'Curriculum knowledge base': 'பாடத்திட்ட அறிவுத்தளம்',
    'Official drafts require review before publication. Stage and age do not establish equivalence.': 'வெளியிடும் முன் அதிகாரப்பூர்வ வரைவுகளை மதிப்பாய்வு செய்யவும். நிலையும் வயதும் சமத்துவத்தை உறுதிப்படுத்தாது.',
    'Register official source': 'அதிகாரப்பூர்வ ஆதாரத்தைப் பதிவு செய்க',
    'Title': 'தலைப்பு',
    'Issuer': 'வெளியிட்ட அமைப்பு',
    'Date checked': 'சரிபார்த்த தேதி',
    'Reuse limits': 'மறுபயன்பாட்டு வரம்புகள்',
    'Scope and uncertainty': 'வரம்பும் உறுதியின்மையும்',
    'Import cited draft JSON': 'ஆதாரத்துடன் வரைவு JSON இறக்குமதி',
    'Use the knowledge import format in the README. Import never publishes a draft.': 'README வடிவத்தைப் பயன்படுத்தவும். இறக்குமதி வரைவை வெளியிடாது.',
    'Import': 'இறக்குமதி',
    'Publish reviewed curriculum': 'மதிப்பாய்வு செய்த பாடத்திட்டத்தை வெளியிடுக',
    'Mapping corrections': 'பொருத்தத் திருத்தங்கள்',
    'Accept proposal': 'முன்மொழிவை ஏற்கவும்',
    'Annotate comparison': 'ஒப்பீட்டுக் குறிப்பைச் சேர்',
    'Comparison type': 'ஒப்பீட்டு வகை',
    'Shared': 'பொதுவானது',
    'Earlier': 'முன்னதாக',
    'Later': 'பின்னதாக',
    'Depth': 'ஆழம்',
    'Assessment': 'மதிப்பீடு',
    'Rationale': 'காரணம்',
    'Source evidence': 'ஆதாரக் குறிப்பு',
    'Curriculum comparison': 'பாடத்திட்ட ஒப்பீடு',
    'Unmapped concepts have unknown coverage. Suggestions require review.': 'பொருத்தமில்லாத கருத்துகளின் கற்பித்தல் நிலை தெரியவில்லை. பரிந்துரைகளை மதிப்பாய்வு செய்யவும்.',
    'Similarity score': 'ஒற்றுமை மதிப்பெண்',
    'Manual proposal': 'கைமுறை முன்மொழிவு',
    'Uncertain, review required': 'உறுதியற்றது, மதிப்பாய்வு தேவை',
    'Request mapping correction': 'பொருத்தத் திருத்தம் கோருக',
    'Submit correction': 'திருத்தத்தைச் சமர்ப்பிக்கவும்',
    'Unconfirmed prerequisites': 'உறுதிசெய்யப்படாத முன்னறிவுத் தேவைகள்',
    'Only verified links determine plan order.': 'சரிபார்த்த இணைப்புகள் மட்டுமே திட்ட வரிசையை நிர்ணயிக்கும்.',
    'Verified prerequisite IDs': 'சரிபார்த்த முன்னறிவுத் தேவைகளின் அடையாளங்கள்',
    'shared': 'பொதுவானது', 'earlier': 'முன்னதாக', 'later': 'பின்னதாக',
    'depth': 'ஆழம்', 'assessment': 'மதிப்பீடு', 'unknown': 'தெரியவில்லை',
    'introduce': 'அறிமுகம்', 'apply': 'பயன்பாடு', 'reason': 'பகுத்தறிதல்',
    'published': 'வெளியிடப்பட்டது', 'accepted': 'ஏற்கப்பட்டது',
    'Concept evidence': 'கருத்துப் புரிதலுக்கான ஆதாரம்',
    'Concepts are counted once per transfer case.': 'ஒவ்வொரு மாற்றுப் பதிவிலும் கருத்துகள் தனித்தனியாக எண்ணப்படுகின்றன.',
    'Invalid service request': 'சேவைக் கோரிக்கை செல்லாது',
    'Access to this page has changed.': 'இந்தப் பக்கத்திற்கான அணுகல் மாறிவிட்டது.',
    'Sign in again': 'மீண்டும் உள்நுழைக',
    'Total concepts': 'மொத்தக் கருத்துகள்',
    'Learning progress summary': 'கற்றல் முன்னேற்றச் சுருக்கம்',
    'Diagnostic completion': 'மதிப்பீட்டு நிறைவு',
    'questions answered': 'கேள்விகளுக்குப் பதிலளிக்கப்பட்டது',
    'Completed': 'நிறைவடைந்தது', 'Not completed': 'நிறைவடையவில்லை',
    'No diagnostic available': 'மதிப்பீடு இன்னும் இல்லை',
    'Approved plan progress': 'அங்கீகரிக்கப்பட்ட திட்டத்தின் முன்னேற்றம்',
    'plan concepts with secure evidence': 'உறுதியான ஆதாரமுள்ள திட்டக் கருத்துகள்',
    'Plan progress reflects secure diagnostic evidence, not lesson completion.': 'திட்ட முன்னேற்றம் மதிப்பீட்டில் உறுதியான ஆதாரத்தைக் குறிக்கிறது. பாட நிறைவை இது அளவிடாது.',
    'Aggregate across transfer cases': 'மாற்றுப் பதிவுகளின் மொத்தம்',
    'available diagnostics completed': 'உள்ள மதிப்பீடுகள் நிறைவடைந்தன',
    'approved plans': 'அங்கீகரிக்கப்பட்ட திட்டங்கள்',
    'Learning continuity': 'கற்றல் தொடர்ச்சி', 'Sign in': 'உள்நுழைக', 'Sign out': 'வெளியேறு',
    'Username': 'பயனர் பெயர்', 'Password': 'கடவுச்சொல்', 'Dashboard': 'முகப்புப் பலகை',
    'Coordinator': 'ஒருங்கிணைப்பாளர்', 'Teacher': 'ஆசிரியர்', 'Student': 'மாணவர்',
    'Transfer cases': 'பள்ளி மாறிய மாணவர் பதிவுகள்', 'New transfer': 'புதிய மாற்றுப் பதிவு',
    'Create': 'உருவாக்கு', 'Grade': 'வகுப்பு', 'Previous curriculum': 'முந்தைய பாடத்திட்டம்',
    'Receiving curriculum': 'புதிய பாடத்திட்டம்', 'Curriculum import': 'பாடத்திட்ட இறக்குமதி',
    'Board': 'கல்வி வாரியம்', 'Version': 'பதிப்பு', 'Import CSV': 'CSV இறக்குமதி',
    'Mapping review': 'பொருத்த மதிப்பாய்வு', 'Propose matches': 'பொருத்தங்களைப் பரிந்துரை',
    'Source concept': 'மூலக் கருத்து', 'Curriculum': 'பாடத்திட்டம்', 'Verify': 'சரிபார்',
    'Reject': 'நிராகரி', 'Prerequisites': 'முன்னறிவுத் தேவைகள்', 'Before': 'முன்னதாக',
    'After': 'பின்னர்', 'Add prerequisite': 'முன்னறிவுத் தேவையைச் சேர்', 'Audit history': 'தணிக்கை வரலாறு',
    'Gap report': 'கற்றல் இடைவெளி அறிக்கை', 'Concept': 'கருத்து', 'Curriculum match': 'பாடத்திட்டப் பொருத்தம்',
    'Evidence': 'ஆதாரம்', 'Possible gap': 'சாத்தியமான இடைவெளி', 'Matched': 'பொருந்துகிறது',
    'secure': 'புரிதல் உறுதி', 'practice': 'பயிற்சி தேவை', 'untested': 'இன்னும் மதிப்பிடவில்லை',
    'review': 'மொழி மதிப்பாய்வு தேவை', 'pending': 'நிலுவையில்', 'verified': 'சரிபார்க்கப்பட்டது',
    'rejected': 'நிராகரிக்கப்பட்டது', 'draft': 'வரைவு', 'approved': 'அங்கீகரிக்கப்பட்டது',
    'Learning plan': 'கற்றல் திட்டம்', 'Generate draft': 'வரைவு உருவாக்கு', 'Save new version': 'புதிய பதிப்பைச் சேமி',
    'Approve': 'அங்கீகரி', 'Diagnostic': 'கற்றல் மதிப்பீடு', 'Submit answers': 'பதில்களைச் சமர்ப்பி',
    'Language confusion': 'மொழி புரிவதில் சிரமம்', 'Progress': 'முன்னேற்றம்',
    'Create diagnostic': 'மதிப்பீட்டை உருவாக்கு', 'Question in English': 'ஆங்கிலக் கேள்வி',
    'Question in Tamil': 'தமிழ்க் கேள்வி', 'Expected answer': 'எதிர்பார்க்கும் பதில்',
    'Print report': 'அறிக்கையை அச்சிடு', 'No records yet': 'பதிவுகள் இன்னும் இல்லை',
    'Yes': 'ஆம்', 'No': 'இல்லை', 'Report': 'அறிக்கை', 'Items': 'உருப்படிகள்',
    'Order concept IDs': 'கருத்து அடையாளங்களின் வரிசை', 'Latest diagnostic': 'சமீபத்திய மதிப்பீடு',
    'Results': 'முடிவுகள்', 'No approved plan yet': 'அங்கீகரிக்கப்பட்ட திட்டம் இன்னும் இல்லை',
    'Next topics': 'அடுத்த தலைப்புகள்', 'Review': 'மதிப்பாய்வு', 'Answer': 'பதில்',
    'Assigned learners': 'ஒதுக்கப்பட்ட மாணவர்கள்', 'Add synthetic learner': 'செயற்கை மாணவர் பதிவைச் சேர்',
    'Synthetic ID': 'செயற்கை அடையாளம்', 'Language': 'மொழி', 'Save': 'சேமி',
    'Learner created': 'மாணவர் பதிவு உருவாக்கப்பட்டது',
    'Target concept': 'இலக்குக் கருத்து', 'Propose mapping': 'பொருத்தத்தைப் பரிந்துரை',
    'Preview plan': 'திட்டத்தை முன்னோட்டமிடு', 'Save draft': 'வரைவைச் சேமி',
    'Review suggested items before saving a draft.': 'வரைவைச் சேமிக்கும் முன் பரிந்துரைகளை மதிப்பாய்வு செய்யவும்.',
    'Navigation': 'வழிசெலுத்தல்', 'Skip to content': 'உள்ளடக்கத்திற்குச் செல்',
    'coordinator': 'ஒருங்கிணைப்பாளர்', 'teacher': 'ஆசிரியர்', 'student': 'மாணவர்',
    'Student ID': 'மாணவர் அடையாளம்',
    'UTF-8 CSV · code,title_en,title_ta,description,term · 500 rows maximum': 'UTF-8 CSV · code,title_en,title_ta,description,term · அதிகபட்சம் 500 வரிசைகள்',
    'A curriculum match describes prior coverage. Diagnostic answers provide evidence of understanding.': 'பாடத்திட்டப் பொருத்தம் முந்தைய கற்றல் உள்ளடக்கத்தைக் குறிக்கிறது. மதிப்பீட்டுப் பதில்கள் புரிதலுக்கான ஆதாரத்தை வழங்குகின்றன.',
    'New information is available.': 'புதிய தகவல் கிடைக்கிறது.', 'Reload this page': 'இந்தப் பக்கத்தை மீண்டும் ஏற்று',
    'Sign in failed. Check your username and password.': 'உள்நுழைய முடியவில்லை. பயனர் பெயரையும் கடவுச்சொல்லையும் சரிபார்க்கவும்.',
    'Set the local password with the Django changepassword command before signing in.': 'உள்நுழைவதற்கு முன் Django changepassword கட்டளையால் உள்ளூர் கடவுச்சொல்லை அமைக்கவும்.',
    'Saved': 'சேமிக்கப்பட்டது', 'Check the form values': 'படிவ விவரங்களைச் சரிபார்க்கவும்',
    'Transfer already exists': 'மாற்றுப் பதிவு ஏற்கெனவே உள்ளது',
    'Choose two concepts': 'இரண்டு கருத்துகளைத் தேர்ந்தெடுக்கவும்',
    'Choose two different concepts': 'இரண்டு வெவ்வேறு கருத்துகளைத் தேர்ந்தெடுக்கவும்',
    'An empty plan cannot be approved': 'வெற்றுத் திட்டத்தை அங்கீகரிக்க முடியாது',
    'Choose a supported language': 'ஆதரிக்கப்படும் மொழியைத் தேர்ந்தெடுக்கவும்',
    'Choose different curricula and a supported language': 'வெவ்வேறு பாடத்திட்டங்களையும் ஆதரிக்கப்படும் மொழியையும் தேர்ந்தெடுக்கவும்',
    'Choose different curricula': 'வெவ்வேறு பாடத்திட்டங்களைத் தேர்ந்தெடுக்கவும்',
    'Choose valid curricula': 'சரியான பாடத்திட்டங்களைத் தேர்ந்தெடுக்கவும்',
    'CSV has no concepts': 'CSV கோப்பில் கருத்துகள் இல்லை',
    'Curriculum version already exists': 'இந்தப் பாடத்திட்டப் பதிப்பு ஏற்கெனவே உள்ளது',
    'Diagnostic evidence changed. Generate a new draft': 'மதிப்பீட்டு ஆதாரம் மாறிவிட்டது. புதிய வரைவை உருவாக்கவும்',
    'Duplicate or cyclic prerequisite': 'மீண்டும் வரும் அல்லது சுழற்சியை உருவாக்கும் முன்னறிவுத் தேவை',
    'Each question needs a receiving concept, both prompts and a short answer': 'ஒவ்வொரு கேள்விக்கும் புதிய பாடத்திட்டக் கருத்து, இரு மொழிக் கேள்விகள் மற்றும் குறும்பதில் தேவை',
    'Expected code,title_en,title_ta,description,term columns': 'code,title_en,title_ta,description,term நெடுவரிசைகள் தேவை',
    'Include each unconfirmed prerequisite before its dependent concept': 'உறுதிப்படுத்தப்படாத முன்னறிவுக் கருத்தை அதனைச் சார்ந்த கருத்துக்கு முன் சேர்க்கவும்',
    'Internal service is not configured': 'உள் சேவை அமைக்கப்படவில்லை',
    'Internal service unavailable': 'உள் சேவை கிடைக்கவில்லை',
    'Incomplete service response': 'சேவையின் பதில் முழுமையாக இல்லை',
    'Internal service URL must use a loopback or private IP address': 'உள் சேவை முகவரி உள்ளூர் அல்லது தனிப்பட்ட IP முகவரியாக இருக்க வேண்டும்',
    'Invalid curriculum details': 'பாடத்திட்ட விவரங்கள் தவறானவை',
    'Invalid decision': 'முடிவு செல்லாது',
    'Invalid internal matching response': 'உள் பொருத்தச் சேவையின் பதில் செல்லாது',
    'Invalid internal planning response': 'உள் திட்டச் சேவையின் பதில் செல்லாது',
    'Invalid or duplicate concept row': 'கருத்து வரிசை செல்லாது அல்லது மீண்டும் வருகிறது',
    'Invalid row or more than 500 rows': 'வரிசை செல்லாது அல்லது 500 வரிசைகளுக்கு மேல் உள்ளது',
    'Invalid service response': 'சேவையின் பதில் செல்லாது',
    'Invalid UTF-8 CSV': 'UTF-8 CSV கோப்பு செல்லாது',
    'Mapping already exists': 'பொருத்தம் ஏற்கெனவே உள்ளது',
    'Mapping already reviewed': 'பொருத்தம் ஏற்கெனவே மதிப்பாய்வு செய்யப்பட்டது',
    'Mappings must connect different curricula': 'பொருத்தம் வெவ்வேறு பாடத்திட்டங்களை இணைக்க வேண்டும்',
    'Only pending prerequisites can be reviewed': 'நிலுவையிலுள்ள முன்னறிவுத் தேவைகளை மட்டுமே மதிப்பாய்வு செய்யலாம்',
    'Only receiving concepts needing assessment or practice can be included': 'மதிப்பீடு அல்லது பயிற்சி தேவைப்படும் புதிய பாடத்திட்டக் கருத்துகளை மட்டுமே சேர்க்கலாம்',
    'Only the latest draft can be reviewed': 'சமீபத்திய வரைவை மட்டுமே மதிப்பாய்வு செய்யலாம்',
    'Plan changed. Reload before editing': 'திட்டம் மாறிவிட்டது. திருத்தும் முன் பக்கத்தை மீண்டும் ஏற்றவும்',
    'Prerequisite graph contains a cycle': 'முன்னறிவுத் தேவைகளில் சுழற்சி உள்ளது',
    'Prerequisites must be in the same curriculum': 'முன்னறிவுத் தேவைகள் ஒரே பாடத்திட்டத்தில் இருக்க வேண்டும்',
    'Provide a CSV up to 256 KB and a board and version': '256 KB வரை CSV கோப்பையும் வாரியம், பதிப்பு விவரங்களையும் வழங்கவும்',
    'Provide an assessment ID and submission key': 'மதிப்பீட்டு அடையாளத்தையும் சமர்ப்பிப்புச் சாவியையும் வழங்கவும்',
    'Provide between 1 and 20 questions': '1 முதல் 20 கேள்விகளை வழங்கவும்',
    'Provide one short answer per question': 'ஒவ்வொரு கேள்விக்கும் ஒரு குறும்பதிலை வழங்கவும்',
    'Provide unique concept IDs': 'தனித்த கருத்து அடையாளங்களை வழங்கவும்',
    'Synthetic ID already exists or learner data is invalid': 'செயற்கை அடையாளம் ஏற்கெனவே உள்ளது அல்லது மாணவர் விவரம் செல்லாது',
    'Teacher role required': 'ஆசிரியர் அனுமதி தேவை',
    'Use a synthetic ID such as SYN-003': 'SYN-003 போன்ற செயற்கை அடையாளத்தைப் பயன்படுத்தவும்',
    'Submission key already used': 'சமர்ப்பிப்புச் சாவி ஏற்கெனவே பயன்படுத்தப்பட்டது',
    'Diagnostic changed. Reload before submitting': 'மதிப்பீடு மாறிவிட்டது. சமர்ப்பிக்கும் முன் பக்கத்தை மீண்டும் ஏற்றவும்',
    'Submission key was used with different answers': 'அதே சமர்ப்பிப்புச் சாவியில் வேறு பதில்கள் உள்ளன',
    'Diagnostic evidence indicates practice': 'மதிப்பீட்டு ஆதாரத்தின்படி பயிற்சி தேவை',
    'Language confusion flagged. Review with the learner': 'மொழிப் புரிதலில் சிரமம் குறிக்கப்பட்டுள்ளது. மாணவருடன் மதிப்பாய்வு செய்யவும்',
    'No diagnostic evidence yet. Assess first': 'மதிப்பீட்டு ஆதாரம் இன்னும் இல்லை. முதலில் மதிப்பிடவும்',
    'Evidence questions': 'ஆதாரக் கேள்விகள்',
}


TAMIL.update({
    'Choose a coverage classification': 'உள்ளடக்க வகைப்பாட்டைத் தேர்ந்தெடுக்கவும்',
    'Provide a review rationale': 'மதிப்பாய்வுக்கான காரணத்தை வழங்கவும்',
    'Choose valid curriculum references': 'செல்லுபடியான பாடத்திட்ட மேற்கோள்களைத் தேர்ந்தெடுக்கவும்',
    'Choose a receiving concept for this transfer': 'இந்த மாற்றத்திற்கான பெறும் கருத்தைத் தேர்ந்தெடுக்கவும்',
    'Choose an outcome of the receiving concept': 'பெறும் கருத்தின் கற்றல் விளைவைத் தேர்ந்தெடுக்கவும்',
    'Choose references from the prior curriculum': 'முந்தைய பாடத்திட்ட மேற்கோள்களைத் தேர்ந்தெடுக்கவும்',
    'Choose a mapping for this transfer outcome': 'இந்தக் கற்றல் விளைவுக்கான பொருத்தத்தைத் தேர்ந்தெடுக்கவும்',
    'Select the prior concept and matching outcome': 'முந்தைய கருத்தையும் பொருந்தும் கற்றல் விளைவையும் தேர்ந்தெடுக்கவும்',
    'Missing requires complete prior coverage and no source match': 'இல்லாதது எனக் குறிக்க முழுமையான முந்தைய உள்ளடக்கமும் பொருத்தமின்மையும் தேவை',
    'Choose a mapping to reject': 'நிராகரிக்க ஒரு பொருத்தத்தைத் தேர்ந்தெடுக்கவும்',
    'No reviewed outcome comparison is available.': 'மதிப்பாய்வு செய்யப்பட்ட கற்றல் விளைவு ஒப்பீடு கிடைக்கவில்லை.',
    'Reviewed comparison of the prior and receiving curriculum.': 'முந்தைய மற்றும் பெறும் பாடத்திட்டங்களின் மதிப்பாய்வு செய்யப்பட்ட ஒப்பீடு.',
    'Assigned teacher required': 'ஒதுக்கப்பட்ட ஆசிரியர் தேவை',
    'Provide a short plan review note': 'சுருக்கமான திட்ட மதிப்பாய்வுக் குறிப்பை வழங்கவும்',
    'Choose unique plan positions': 'தனித்தனி திட்ட வரிசைகளைத் தேர்ந்தெடுக்கவும்',
    'uncertain': 'உறுதியற்றது', 'missing': 'இல்லாதது',
    'Teacher review': 'ஆசிரியர் மதிப்பாய்வு', 'Prior source': 'முந்தைய ஆதாரம்',
    'Reject mapping for this transfer': 'இந்த மாற்றத்திற்கான பொருத்தத்தை நிராகரிக்கவும்',
    'Review outcome coverage': 'கற்றல் விளைவின் உள்ளடக்கத்தை மதிப்பாய்வு செய்க',
    'Prior concept': 'முந்தைய கருத்து', 'Save coverage review': 'மதிப்பாய்வைச் சேமிக்கவும்',
    'Earlier and later describe prior coverage relative to the receiving curriculum.': 'பெறும் பாடத்திட்டத்துடன் ஒப்பிடும்போது முந்தைய உள்ளடக்கம் முன்னதாகவா பின்னதாகவா கற்பிக்கப்பட்டது என்பதைக் குறிக்கும்.',
    'Coverage review history': 'உள்ளடக்க மதிப்பாய்வு வரலாறு',
    'Include item': 'உருப்படியைச் சேர்க்கவும்', 'Plan position': 'திட்ட வரிசை',
    'Required before': 'முன்னதாகத் தேவை',
    'Coverage or prerequisites changed. Generate a new draft': 'உள்ளடக்கம் அல்லது முன்னறிவுத் தேவைகள் மாறியுள்ளன. புதிய வரைவை உருவாக்கவும்',
    'Provide a review rationale': 'மதிப்பாய்வுக்கான காரணத்தை வழங்கவும்',
    'Provide a plan review note': 'திட்ட மதிப்பாய்வுக் குறிப்பை வழங்கவும்',
    'Score features': 'மதிப்பெண் கூறுகள்',
    'Suggestions require human review': 'பரிந்துரைகளுக்கு மனித மதிப்பாய்வு தேவை',
    'Transliteration': 'ஒலிபெயர்ப்பு', 'Strongest signals': 'வலுவான கூறுகள்',
    'Strand': 'பிரிவு', 'Outcome verbs': 'கற்றல் விளைவு வினைச்சொற்கள்',
    'Verified prerequisite': 'சரிபார்த்த முன்னறிவுத் தேவை',
    'Score contributions': 'மதிப்பெண் பங்களிப்புகள்',
    'lexical': 'சொல் ஒற்றுமை', 'strand': 'பிரிவு', 'verbs': 'வினைச்சொற்கள்',
    'verified_prerequisites': 'சரிபார்த்த முன்னறிவுத் தேவைகள்',
    'Status': 'நிலை', 'Source': 'ஆதாரம்',
    'Previous version': 'முந்தைய பதிப்பு',
    'Preview curriculum imports': 'பாடத்திட்ட இறக்குமதிகளை முன்னோட்டமிடுக',
    'Validated metadata': 'சரிபார்க்கப்பட்ட விவரங்கள்',
    'Validate and preview': 'சரிபார்த்து முன்னோட்டமிடுக',
    'Validate metadata before reviewing and importing a draft.': 'வரைவை மதிப்பாய்வு செய்து இறக்குமதி செய்வதற்கு முன் விவரங்களைச் சரிபார்க்கவும்.',
    'Review note': 'மதிப்பாய்வுக் குறிப்பு',
    'Mark reviewed': 'மதிப்பாய்வு முடிந்ததாகக் குறிக்கவும்',
    'Import as draft': 'வரைவாக இறக்குமதி செய்க',
    'All imports': 'அனைத்து இறக்குமதிகளும்',
    'Curriculum ID': 'பாடத்திட்ட அடையாளம்',
    'Publication and mapping verification are separate reviews.': 'வெளியீடும் பொருத்தச் சரிபார்ப்பும் தனித்தனி மதிப்பாய்வுகள்.',
    'validated': 'சரிபார்க்கப்பட்டது', 'reviewed': 'மதிப்பாய்வு செய்யப்பட்டது',
    'rejected': 'நிராகரிக்கப்பட்டது', 'imported': 'இறக்குமதி செய்யப்பட்டது',
})


@register.filter
def tr(value, language):
    if language != 'ta':
        if language in ('hi', 'te', 'ml', 'kn', 'bn', 'mr', 'gu'):
            from bridge.ui_translations import catalogue
            keys = catalogue()[language]
            key = next((k for k in keys if k.casefold() == str(value).casefold()), None)
            if key:
                return keys[key]
        return value
    value = str(value)
    if value in TAMIL:
        return TAMIL[value]
    # Stored plan reasons retain the original evidence identifiers.
    for prefix in ('Diagnostic evidence indicates practice', 'Language confusion flagged. Review with the learner', 'No diagnostic evidence yet. Assess first'):
        if value.startswith(prefix + '. Evidence questions '):
            return TAMIL[prefix] + ' · ' + TAMIL['Evidence questions'] + ' ' + value.split('. Evidence questions ', 1)[1]
    return value


@register.filter
def import_error(value, language):
    """Localize validation feedback while retaining JSON paths for correction."""
    if language != 'ta':
        if language in ('hi', 'te', 'ml', 'kn', 'bn', 'mr', 'gu'):
            from bridge.ui_translations import catalogue
            keys = catalogue()[language]
            key = next((k for k in keys if k.casefold() == str(value).casefold()), None)
            if key:
                return keys[key]
        return value
    messages = {
        'missing or unknown fields': 'தேவையான புலங்கள் இல்லை அல்லது அறியப்படாத புலங்கள் உள்ளன',
        'Invalid curriculum JSON': 'பாடத்திட்ட JSON செல்லுபடியாகவில்லை',
        'Curriculum JSON exceeds 128 KB': 'பாடத்திட்ட JSON அளவு 128 KB ஐ மீறுகிறது',
        'Duplicate JSON field': 'JSON புலம் மீண்டும் உள்ளது',
        'Invalid JSON number': 'JSON எண் செல்லுபடியாகவில்லை',
        'provide Tamil text': 'தமிழ் உரையை வழங்கவும்',
        'provide English text': 'ஆங்கில உரையை வழங்கவும்',
    }
    value = str(value)
    if value in messages:
        return messages[value]
    path, separator, detail = value.partition(': ')
    if separator and detail in messages:
        return path + ': ' + messages[detail]
    return value

TAMIL.update({"Curriculum catalogue":"பாடத்திட்டப் பட்டியல்","Catalogue coverage is partial. Local stages do not imply equivalent grades.":"பட்டியல் பகுதியளவு உள்ளது. உள்ளூர் நிலைகள் சமமான வகுப்புகளைக் குறிக்காது.","Compare catalogue entries":"பட்டியல் பதிவுகளை ஒப்பிடுக","Coverage report":"உள்ளடக்க அறிக்கை","Import catalogue metadata":"பட்டியல் விவரங்களை இறக்குமதி செய்க","Filter catalogue":"பட்டியலை வடிகட்டுக","Search":"தேடுக","Country or jurisdiction":"நாடு அல்லது நிர்வாகப் பகுதி","Curriculum type":"பாடத்திட்ட வகை","All":"அனைத்தும்","Subject":"பாடம்","Local grade or stage":"உள்ளூர் வகுப்பு அல்லது நிலை","Language":"மொழி","Review status":"மதிப்பாய்வு நிலை","Apply filters":"வடிகட்டுக","Entries":"பதிவுகள்","Outdated":"காலாவதியானது","Official source":"அதிகாரப்பூர்வ ஆதாரம்","Stored outcome annotations":"சேமித்த கற்றல் விளைவுக் குறிப்புகள்","No matching entries":"பொருந்தும் பதிவுகள் இல்லை","Source provenance":"ஆதாரத்தின் விவரம்","Effective dates":"நடைமுறைத் தேதிகள்","Unresolved questions":"தீர்க்கப்படாத கேள்விகள்","Reviewer":"மதிப்பாய்வாளர்","Source availability":"ஆதாரத்தில் கிடைக்கும் தகவல்","No stored outcomes":"சேமித்த கற்றல் விளைவுகள் இல்லை","Review entry":"பதிவை மதிப்பாய்வு செய்க","Choose the same subject. Stage names are local and do not establish equivalence.":"ஒரே பாடத்தைத் தேர்ந்தெடுக்கவும். உள்ளூர் நிலைப் பெயர்கள் சமத்துவத்தை உறுதிப்படுத்தாது.","First entry":"முதல் பதிவு","Second entry":"இரண்டாம் பதிவு","Compare":"ஒப்பிடுக","Suggestions require human review. Missing annotations do not establish a learning gap.":"பரிந்துரைகளுக்கு மனித மதிப்பாய்வு தேவை. குறிப்புகள் இல்லாதது கற்றல் இடைவெளியை உறுதிப்படுத்தாது.","Preview checks metadata only. Import creates a pending entry.":"முன்னோட்டம் விவரங்களை மட்டும் சரிபார்க்கும். இறக்குமதி நிலுவைப் பதிவை உருவாக்கும்.","See README for the JSON format.":"JSON வடிவத்திற்கு README ஐப் பார்க்கவும்.","Preview":"முன்னோட்டம்","Review note":"மதிப்பாய்வுக் குறிப்பு","Mark reviewed":"மதிப்பாய்வு செய்ததாகக் குறிக்கவும்","Reject":"நிராகரிக்கவும்","Catalogue JSON":"பட்டியல் JSON","Counts describe stored entries only. No global completeness is implied.":"எண்ணிக்கைகள் சேமித்த பதிவுகளை மட்டும் குறிக்கும். உலகளாவிய முழுமையை உறுதிப்படுத்தாது.","National framework":"தேசியக் கட்டமைப்பு","State or provincial curriculum":"மாநில அல்லது மாகாணப் பாடத்திட்டம்","Examination board":"தேர்வு வாரியம்","International programme":"சர்வதேசத் திட்டம்","Pending review":"மதிப்பாய்வு நிலுவை","Coordinator reviewed":"ஒருங்கிணைப்பாளர் மதிப்பாய்வு செய்தது","Rejected":"நிராகரிக்கப்பட்டது","outcomes":"கற்றல் விளைவுகள்","topics":"தலைப்புகள்","assessment":"மதிப்பீடு","prerequisites":"முன்னறிவுத் தேவைகள்","bilingual":"இருமொழி உரை","available":"கிடைக்கிறது","not_found":"கண்டறியப்படவில்லை","unknown":"தெரியவில்லை","country":"நாடு","region":"மாநிலம் அல்லது மாகாணம்","kind":"வகை","authority":"வெளியிட்ட அமைப்பு","programme":"திட்டம்","subject":"பாடம்","local_stage":"உள்ளூர் நிலை","language":"மொழி","edition":"பதிப்பு","source_url":"ஆதார இணைப்பு","review_status":"மதிப்பாய்வு நிலை"})

TAMIL.update({'Suggestions for human review': 'மனித மதிப்பாய்வுக்கான பரிந்துரைகள்', 'Shared words in stored annotations suggest candidates only. Different languages are not matched automatically. Reviews do not change learner plans.': 'சேமித்த குறிப்புகளில் உள்ள பொதுச் சொற்கள் சாத்தியமான பொருத்தங்களை மட்டுமே பரிந்துரைக்கின்றன. வெவ்வேறு மொழிகள் தானாகப் பொருத்தப்படுவதில்லை. மதிப்பாய்வு கற்றல் திட்டங்களை மாற்றாது.', 'Shared words': 'பொதுச் சொற்கள்', 'Review note': 'மதிப்பாய்வுக் குறிப்பு', 'Verify pair': 'இணையைச் சரிபார்க்கவும்', 'Reject pair': 'இணையை நிராகரிக்கவும்', 'Pending human review. Both entries must be reviewed and current before a pair can be verified.': 'மனித மதிப்பாய்வு நிலுவையில் உள்ளது. இணையைச் சரிபார்க்க இரு பதிவுகளும் மதிப்பாய்வு செய்யப்பட்டு நடப்பில் இருக்க வேண்டும்.', 'No shared-word suggestions from stored annotations.': 'சேமித்த குறிப்புகளில் பொதுச் சொல் பரிந்துரைகள் இல்லை.'})

TAMIL.update({'Stage system':'நிலை முறை','Grade or class':'வகுப்பு','Year':'ஆண்டு','Key stage':'முக்கிய நிலை','Stage':'நிலை','Programme year':'திட்ட ஆண்டு','Unknown':'தெரியவில்லை','grade':'வகுப்பு','year':'ஆண்டு','key_stage':'முக்கிய நிலை','stage':'நிலை','programme_year':'திட்ட ஆண்டு'})

TAMIL.update({'Incomplete outcome coverage':'முழுமையற்ற கற்றல் விளைவுத் தகவல்','Effective dates unknown':'நடைமுறைத் தேதிகள் தெரியவில்லை','verified':'சரிபார்க்கப்பட்டது','rejected':'நிராகரிக்கப்பட்டது','Choose two different catalogue entries.':'இரண்டு வெவ்வேறு பதிவுகளைத் தேர்ந்தெடுக்கவும்.','Choose entries for the same subject.':'ஒரே பாடத்தின் பதிவுகளைத் தேர்ந்தெடுக்கவும்.'})

TAMIL['Pending human review. Both entries must be reviewed and not known to be outdated before a pair can be verified.'] = 'இணையைச் சரிபார்க்க இரு பதிவுகளும் மதிப்பாய்வு செய்யப்பட்டிருக்க வேண்டும். அவை காலாவதியானதாக அறியப்பட்டிருக்கக் கூடாது.'
TAMIL.update({"State or province":"மாநிலம் அல்லது மாகாணம்","Authority":"வெளியிட்ட அமைப்பு","Programme":"திட்டம்","Local grade or year number":"உள்ளூர் வகுப்பு அல்லது ஆண்டு எண்","Edition":"பதிப்பு","Clear filters":"வடிகட்டிகளை நீக்குக","Revision":"திருத்தப் பதிப்பு","Metadata only":"விவரங்கள் மட்டும்","Partial annotations":"பகுதியளவு குறிப்புகள்","Declared bounded scope":"குறிப்பிட்ட வரம்பு","Source check stale":"ஆதாரச் சரிபார்ப்பு பழையது","Not yet effective":"இன்னும் நடைமுறையில் இல்லை","Scope evidence":"வரம்புக்கான ஆதாரம்","Sequence evidence":"வரிசைக்கான ஆதாரம்","Superseded revision":"முந்தைய திருத்தப் பதிப்பு","Previous revision":"முந்தைய பதிப்பு","Update metadata":"விவரங்களைப் புதுப்பிக்கவும்","Saving creates a new pending revision. Previous reviews remain in history.":"சேமித்தால் புதிய நிலுவைப் பதிப்பு உருவாகும். முந்தைய மதிப்பாய்வுகள் வரலாற்றில் இருக்கும்.","Save revision":"திருத்தப் பதிப்பைச் சேமிக்கவும்","Outcome comparison":"கற்றல் விளைவு ஒப்பீடு","shared":"பொதுவானது","unique":"குறிப்பிட்ட வரம்பில் தனித்துவமானது","unverified":"சரிபார்க்கப்படாதது","Differently sequenced":"வேறு வரிசையில் உள்ளது","Reviewed pair":"மதிப்பாய்வு செய்த இணை","Target evidence":"இலக்கு ஆதாரம்","Target source locator":"இலக்கு ஆதாரத்தின் பகுதி","Record absence within target scope":"இலக்கு வரம்பில் இல்லாததைப் பதிவு செய்க","Review any outcome pair":"எந்தக் கற்றல் விளைவு இணைக்கும் மதிப்பாய்வு","Compare the cited scope before confirming a shared outcome, including across languages.":"பொதுவான விளைவை உறுதிப்படுத்தும் முன் ஆதார வரம்பை ஒப்பிடவும். வெவ்வேறு மொழிகளையும் ஒப்பிடலாம்.","Confirm shared outcome":"பொதுவான விளைவை உறுதிப்படுத்தவும்","Metadata entries":"விவரப் பதிவுகள்","Entries with outcomes":"கற்றல் விளைவுள்ள பதிவுகள்","Reviewed bounded scopes":"மதிப்பாய்வு செய்த வரம்புகள்","Value":"மதிப்பு","Stale means the source check is over 365 days old. Outdated means the recorded effective end date has passed.":"365 நாட்களுக்கு மேல் பழைய சரிபார்ப்பு பழையதாகக் குறிக்கப்படும். நடைமுறை முடிவுத் தேதி கடந்தால் காலாவதியானதாகக் குறிக்கப்படும்.","grade_year":"வகுப்பு அல்லது ஆண்டு","content_scope":"உள்ளடக்க வரம்பு"})

TAMIL.update({
    'Choose a stage system to distinguish local numbering.': 'உள்ளூர் எண் முறையை வேறுபடுத்த நிலை முறையைத் தேர்ந்தெடுக்கவும்.',
    'The recorded edition labels differ. Check each source before interpreting differences.': 'பதிவுசெய்த பதிப்புகள் வேறுபடுகின்றன. வேறுபாடுகளைப் புரிந்துகொள்ளும் முன் ஒவ்வொரு ஆதாரத்தையும் சரிபார்க்கவும்.',
    'Evidence is sparse. There may be too few annotations or no reviewed shared pairs to compare sequence or scope.': 'ஆதாரம் குறைவாக உள்ளது. வரிசை அல்லது வரம்பை ஒப்பிட போதிய குறிப்புகளோ மதிப்பாய்வு செய்த பொதுவான இணைகளோ இல்லாமல் இருக்கலாம்.',
    'An unmatched annotation is absent from the imported comparison data. It does not establish that a curriculum does not teach it.': 'பொருந்தாத குறிப்பு இறக்குமதி செய்த ஒப்பீட்டுத் தரவில் இல்லை. அந்தப் பாடத்திட்டம் அதைக் கற்பிப்பதில்லை என்பதை இது உறுதிப்படுத்தாது.',
    'Annotation review': 'குறிப்பின் மதிப்பாய்வு',
    'Review annotation': 'குறிப்பை மதிப்பாய்வு செய்க',
    'Save curator suggestion': 'ஒருங்கிணைப்பாளர் பரிந்துரையைச் சேமிக்கவும்',
    'Recorded curator suggestions': 'பதிவுசெய்த ஒருங்கிணைப்பாளர் பரிந்துரைகள்',
    'Suggestions are hypotheses and do not verify a mapping.': 'பரிந்துரைகள் சாத்தியமானவை மட்டுமே. அவை பொருத்தத்தை உறுதிப்படுத்தாது.',
    'No recorded curator suggestions': 'பதிவுசெய்த ஒருங்கிணைப்பாளர் பரிந்துரைகள் இல்லை',
    'rejected': 'நிராகரிக்கப்பட்டது',
})
TAMIL.update({
    'Synthetic teaching references': 'செயற்கைக் கற்றல் விளைவுகளின் ஆதாரக் குறிப்புகள்',
    'References are illustrative and do not verify curriculum equivalence.': 'ஆதாரக் குறிப்புகள் எடுத்துக்காட்டுகள் மட்டுமே. அவை பாடத்திட்டச் சமத்துவத்தை உறுதிப்படுத்தாது.',
    'Review reference': 'ஆதாரக் குறிப்பை மதிப்பாய்வு செய்க',
    'Synthetic outcome': 'செயற்கைக் கற்றல் விளைவு',
    'Propose reference': 'ஆதாரக் குறிப்பைப் பரிந்துரைக்கவும்',
    'Illustrative catalogue reference': 'எடுத்துக்காட்டுப் பட்டியல் ஆதாரம்',
    'Source review required': 'ஆதார மதிப்பாய்வு தேவை',
    'Journey type': 'கற்றல் மாற்ற வகை',
    'Class progression': 'அடுத்த வகுப்பிற்கு முன்னேற்றம்',
    'Same-class transfer': 'அதே வகுப்பில் மாற்றம்',
    'Promotion and relocation': 'வகுப்பு முன்னேற்றமும் இடமாற்றமும்',
    'Journey rationale': 'கற்றல் மாற்றத்திற்கான காரணம்',
    'Journey context': 'கற்றல் மாற்ற விவரங்கள்',
    'Local year labels do not establish international grade equivalence.': 'உள்ளூர் ஆண்டு பெயர்கள் சர்வதேச வகுப்புச் சமத்துவத்தை உறுதிப்படுத்தாது.',
    'Unspecified': 'குறிப்பிடப்படவில்லை',
    'Reviewed': 'மதிப்பாய்வு செய்யப்பட்டது',
})
TAMIL.update({'Prior curriculum': 'முந்தைய பாடத்திட்டம்', 'Receiving curriculum': 'பெறும் பாடத்திட்டம்'})
TAMIL.update({
    'Another update is in progress. Reload and retry': 'மற்றொரு புதுப்பிப்பு நடைபெறுகிறது. மீண்டும் ஏற்றி முயற்சிக்கவும்.',
    'Assigned learner required': 'ஒதுக்கப்பட்ட கற்பவர் தேவை.',
    'Transfer already exists': 'கற்றல் மாற்றம் ஏற்கனவே உள்ளது.',
    'Choose different curricula in the same subject': 'ஒரே பாடத்தின் வெவ்வேறு பாடத்திட்டங்களைத் தேர்ந்தெடுக்கவும்.',
    'Choose a valid journey and short rationale': 'சரியான மாற்ற வகையையும் சுருக்கமான காரணத்தையும் வழங்கவும்.',
    'Provide a journey rationale': 'கற்றல் மாற்றத்திற்கான காரணத்தை வழங்கவும்.',
    'Progression requires distinct local years in the same system': 'முன்னேற்றத்திற்கு ஒரே முறையில் வெவ்வேறு உள்ளூர் ஆண்டுகள் தேவை.',
    'Progression requires an increasing local grade': 'முன்னேற்றத்திற்கு உள்ளூர் வகுப்பு உயர வேண்டும்.',
    'Same-system class transfers require the same local year': 'ஒரே முறையில் வகுப்பு மாற்றத்திற்கு உள்ளூர் ஆண்டு ஒன்றாக இருக்க வேண்டும்.',
    'Combined journeys require distinct recorded jurisdictions': 'இணைந்த மாற்றத்திற்கு வெவ்வேறு நிர்வாகப் பகுதிகள் பதிவாகியிருக்க வேண்டும்.',
    'Reference saved.': 'ஆதாரக் குறிப்பு சேமிக்கப்பட்டது.',
    'Reference could not be saved. Check the source review and selection.': 'ஆதாரக் குறிப்பைச் சேமிக்க முடியவில்லை. மதிப்பாய்வையும் தேர்வையும் சரிபார்க்கவும்.',
})
TAMIL.update({
    'Mappings must connect different curricula in the same subject': 'ஒரே பாடத்தில் வெவ்வேறு பாடத்திட்டங்களை இணைக்க வேண்டும்.',
    'Choose a valid reference.': 'சரியான மேற்கோளைத் தேர்ந்தெடுக்கவும்.',
    'Provide a reference rationale.': 'மேற்கோளுக்கான காரணத்தை வழங்கவும்.',
    'Choose an outcome in a synthetic curriculum.': 'கற்பனைப் பாடத்திட்டத்தில் ஓர் கற்றல் விளைவைத் தேர்ந்தெடுக்கவும்.',
    'Choose a current non-rejected annotation.': 'தற்போதைய, நிராகரிக்கப்படாத குறிப்பைத் தேர்ந்தெடுக்கவும்.',
    'Choose a reference in the same subject.': 'அதே பாடத்தில் உள்ள மேற்கோளைத் தேர்ந்தெடுக்கவும்.',
    'This reference already exists.': 'இந்த மேற்கோள் ஏற்கனவே உள்ளது.',
    'Reference not found.': 'மேற்கோள் கிடைக்கவில்லை.',
    'Only pending references can be reviewed.': 'நிலுவையில் உள்ள மேற்கோள்களை மட்டுமே மதிப்பாய்வு செய்யலாம்.',
    'Review the current source entry and annotation first.': 'முதலில் தற்போதைய மூலப் பதிவையும் குறிப்பையும் மதிப்பாய்வு செய்யவும்.',
})
TAMIL.update({
    'Review note': 'மதிப்பாய்வுக் குறிப்பு', 'Review source scope': 'ஆதார வரம்பை மதிப்பாய்வு செய்க',
    'Review could not be saved. Check the decision and note.': 'முடிவையும் குறிப்பையும் சரிபார்க்கவும்.',
    'Source review saved.': 'ஆதார மதிப்பாய்வு சேமிக்கப்பட்டது.',
    'States': 'மாநிலங்கள்', 'Union territories': 'ஒன்றியப் பகுதிகள்',
    'Search': 'தேடல்', 'Outcome records': 'கற்றல் விளைவுப் பதிவுகள்',
    'India curriculum register': 'இந்தியப் பாடத்திட்டப் பதிவேடு',
    'Interface translations cover core navigation only. Learning content may appear in English.': 'முக்கிய வழிசெலுத்தல் மட்டும் மொழிபெயர்க்கப்பட்டுள்ளது. கற்றல் உள்ளடக்கம் ஆங்கிலத்தில் இருக்கலாம்.',
    'National bodies and examinations': 'தேசிய அமைப்புகளும் தேர்வுகளும்',
    'Verify school affiliation separately. NCERT provides resources. NTSE is an examination with current availability unverified.': 'பள்ளி இணைப்பைத் தனியாகச் சரிபார்க்கவும். NCERT வளங்களை வழங்குகிறது. NTSE ஒரு தேர்வு; தற்போதைய நிலை உறுதியாகவில்லை.',
    'Source scope': 'ஆதார வரம்பு', 'No linked outcome records': 'இணைக்கப்பட்ட கற்றல் விளைவுப் பதிவுகள் இல்லை',
    'Jurisdiction coverage matrix': 'நிர்வாகப் பகுதி உள்ளடக்க அட்டவணை',
    'State or union territory': 'மாநிலம் அல்லது ஒன்றியப் பகுதி',
    'Directory listings': 'அடைவுப் பதிவுகள்', 'Source scopes': 'ஆதார வரம்புகள்',
    'Directory listings do not establish current school affiliation or syllabus coverage.': 'அடைவுப் பதிவுகள் தற்போதைய பள்ளி இணைப்பையோ பாடத்திட்ட உள்ளடக்கத்தையோ உறுதிசெய்யாது.',
    'Jurisdictions with directory listings': 'அடைவுப் பதிவுள்ள பகுதிகள்',
    'Regional directory listings': 'பிராந்திய அடைவுப் பதிவுகள்', 'Regional source pending': 'பிராந்திய ஆதாரம் நிலுவையில் உள்ளது',
    'Apply filters': 'வடிகட்டிகளைப் பயன்படுத்து', 'State': 'மாநிலம்', 'Union territory': 'ஒன்றியப் பகுதி',
    'Authority': 'அதிகாரம் வழங்கும் அமைப்பு', 'All': 'அனைத்தும்',
    'No matching entries': 'பொருந்தும் பதிவுகள் இல்லை',
})

TAMIL.update({key: TAMIL[key.lower()] for key in ('Secure', 'Practice', 'Untested')})

TAMIL['Directory-reported website'] = 'அடைவில் குறிப்பிடப்பட்ட இணையதளம்'

TAMIL.update({'Academic year': 'கல்வியாண்டு', 'Effective dates': 'நடைமுறைக் காலம்', 'Unknown': 'தெரியவில்லை'})

TAMIL.update({'Scoped board references': 'வரம்புள்ள வாரிய ஆதாரங்கள்', 'No scoped board references': 'வரம்புள்ள வாரிய ஆதாரங்கள் இல்லை'})

TAMIL.update({
    'Scoped authority references': 'வரம்புள்ள கல்வி அமைப்பு ஆதாரங்கள்',
    'No scoped authority references': 'வரம்புள்ள கல்வி அமைப்பு ஆதாரங்கள் இல்லை',
    'Demo learning translations are author supplied and await teacher review.': 'மாதிரிக் கற்றல் மொழிபெயர்ப்புகள் ஆசிரியர் மதிப்பாய்வுக்காகக் காத்திருக்கின்றன.',
})

TAMIL.update({
    'Register source': 'ஆதாரத்தைப் பதிவு செய்க',
    'Source type': 'ஆதார வகை',
    'Official source (allowlisted)': 'அங்கீகரிக்கப்பட்ட அதிகாரப்பூர்வ ஆதாரம்',
    'Declared original or licensed summaries': 'அறிவிக்கப்பட்ட அசல் அல்லது அனுமதி பெற்ற சுருக்கங்கள்',
    'Declared source scope and rights': 'அறிவிக்கப்பட்ட ஆதார வரம்பும் உரிமைகளும்',
    'Complete these fields for declared sources. This declaration requires coordinator review.': 'அறிவிக்கப்பட்ட ஆதாரங்களுக்கு இவற்றை நிரப்பவும். ஒருங்கிணைப்பாளர் மதிப்பாய்வு தேவை.',
    'Rights basis': 'உரிமைக்கான அடிப்படை', 'Choose': 'தேர்ந்தெடுக்கவும்',
    'Original authorship': 'அசல் படைப்பு', 'Documented permission': 'ஆவணப்படுத்தப்பட்ட அனுமதி',
    'Rights reference': 'உரிமைக் குறிப்பு', 'Board': 'கல்வி வாரியம்',
    'Country and state or region': 'நாடு மற்றும் மாநிலம் அல்லது பகுதி',
    'Programme': 'கல்வித் திட்டம்', 'Local grade or year': 'உள்ளூர் வகுப்பு அல்லது ஆண்டு',
    'Subject': 'பாடம்', 'Source medium': 'ஆதார மொழி', 'English': 'ஆங்கிலம்',
    'Tamil': 'தமிழ்', 'English and Tamil': 'ஆங்கிலம் மற்றும் தமிழ்',
    'I confirm authorship or documented permission for these original summaries.': 'இந்த அசல் சுருக்கங்களுக்கான படைப்புரிமை அல்லது ஆவணப்படுத்தப்பட்ட அனுமதியை உறுதிசெய்கிறேன்.',
})

TAMIL.update({
 'Resource library':'கற்றல் வள நூலகம்', 'Search':'தேடல்', 'Resource type':'வள வகை',
 'All types':'அனைத்து வகைகளும்', 'Filter resources':'வளங்களை வடிகட்டுக',
 'Open official source':'அதிகாரப்பூர்வ ஆதாரத்தைத் திறக்கவும்', 'All types':'அனைத்து வகைகளும்', 'Board theme':'பலகை தோற்றம்',
 'Whiteboard':'வெள்ளைப் பலகை', 'Blackboard':'கரும்பலகை', 'Apply':'பயன்படுத்து',
 'Jurisdiction':'நிர்வாகப் பகுதி', 'Grade':'வகுப்பு', 'Subject':'பாடம்',
 'Edition':'பதிப்பு', 'Medium':'பயிற்றுமொழி', 'Term':'பருவம்',
 'Print report':'அறிக்கையை அச்சிடுக', 'Back':'பின்செல்க',
 'Additional concepts appear in the full report':'முழு அறிக்கையில் கூடுதல் கருத்துகள் உள்ளன',
 'Syllabus':'பாடத்திட்டம்', 'Textbook':'பாடநூல்', 'Study':'கற்றல் வளம்', 'Paper':'வினாத்தாள்',
})

from bridge.ui_translations import _STUDENT_KEYS, _STUDENT_ROWS
TAMIL.update(zip(_STUDENT_KEYS, _STUDENT_ROWS["ta"].split("|")))

TAMIL.update({'Approved':'அங்கீகரிக்கப்பட்டது','Clear':'அழிக்கவும்','Draft':'வரைவு','Open':'திறக்கவும்'})

from bridge.ui_translations import _FILTER_KEYS, _FILTER_ROWS
TAMIL.update(zip(_FILTER_KEYS, _FILTER_ROWS["ta"].split("|")))

from bridge.ui_translations import _SIMPLE_KEYS, _SIMPLE_ROWS
TAMIL.update(zip(_SIMPLE_KEYS, _SIMPLE_ROWS["ta"].split("|")))

# Author-drafted guest and library labels; native review pending.
TAMIL.update({'Try a learning activity': 'ஒரு கற்றல் பயிற்சியை முயலுங்கள்', 'Fictional example · Mathematics': 'கற்பனை எடுத்துக்காட்டு · கணிதம்', 'Choose the next step': 'அடுத்த படியைத் தேர்ந்தெடுக்கவும்', 'A learner is practising fractions. Which fraction is equal to 1/2?': 'ஒரு மாணவர் பின்னங்களைப் பயிற்சி செய்கிறார். 1/2 க்கு சமமான பின்னம் எது?', "That's right. 2/4 equals 1/2.": 'சரியான விடை. 2/4 என்பது 1/2 க்கு சமம்.', 'The answer is 2/4. Multiply the top and bottom of 1/2 by 2.': 'விடை 2/4. 1/2 இன் தொகுதியையும் பகுதியையும் 2 ஆல் பெருக்கவும்.', 'Ready for your own learning journey?': 'உங்கள் கற்றல் பயணத்திற்குத் தயாரா?', 'Create an account or sign in to continue with a teacher-approved plan.': 'ஆசிரியர் அங்கீகரித்த திட்டத்தைத் தொடர கணக்கை உருவாக்கவும் அல்லது உள்நுழையவும்.', 'Register': 'பதிவு செய்க', 'Sign in': 'உள்நுழைக', 'Continue browsing': 'தொடர்ந்து பார்க்கவும்', 'Try again': 'மீண்டும் முயலவும்', 'Choose an answer first.': 'முதலில் ஒரு விடையைத் தேர்ந்தெடுக்கவும்.', 'Choose one answer': 'ஒரு விடையைத் தேர்ந்தெடுக்கவும்', 'Check answer': 'விடையைச் சரிபார்க்கவும்', 'Create a learner account': 'கற்றவர் கணக்கை உருவாக்கவும்', 'Nickname': 'புனைப்பெயர்', 'Repeat password': 'கடவுச்சொல்லை மீண்டும் உள்ளிடவும்', 'Choose a nickname. Do not use your real name, email or school details. A teacher must assign your learning record separately.': 'ஒரு புனைப்பெயரைத் தேர்ந்தெடுக்கவும். உண்மையான பெயர், மின்னஞ்சல் அல்லது பள்ளி விவரங்களைப் பயன்படுத்த வேண்டாம். உங்கள் கற்றல் பதிவை ஆசிரியர் தனியாக ஒதுக்க வேண்டும்.', 'Use at least 12 characters. Avoid common passwords and numbers alone.': 'குறைந்தது 12 எழுத்துகளைப் பயன்படுத்தவும். பொதுவான கடவுச்சொற்களையும் எண்களை மட்டும் கொண்ட கடவுச்சொற்களையும் தவிர்க்கவும்.', 'Create account': 'கணக்கை உருவாக்கவும்', 'Already registered?': 'ஏற்கெனவே பதிவு செய்தீர்களா?', 'No reviewed resources are available yet. Ask your teacher about learning materials.': 'மதிப்பாய்வு செய்த கற்றல் வளங்கள் இன்னும் இல்லை. கற்றல் பொருட்கள் குறித்து ஆசிரியரிடம் கேளுங்கள்.', 'No resources match your filters. Clear them or try a different search.': 'வடிகட்டிகளுக்குப் பொருந்தும் வளங்கள் இல்லை. அவற்றை நீக்கவும் அல்லது வேறு தேடலை முயலவும்.', 'No resource records have been submitted yet.': 'வளப் பதிவுகள் இன்னும் சமர்ப்பிக்கப்படவில்லை.', 'Board theme': 'பலகைத் தோற்றம்', 'Language': 'மொழி', "New school? Let's catch up together.": 'புதிய பள்ளியா? ஒன்றாகக் கற்றுக்கொள்வோம்.', 'Every move is different': 'ஒவ்வொரு மாற்றமும் வேறுபடும்', 'Four steps together': 'நான்கு படிகள்', 'Compare': 'ஒப்பிடு', 'Check': 'சரிபார்', 'Bridge': 'இணைப்பு', 'Learn': 'கற்றுக்கொள்', 'Try a small transfer activity': 'ஒரு சிறிய பயிற்சியை முயலுங்கள்', 'Find materials for your next chapter': 'அடுத்த பாடத்திற்கான பொருட்களைக் கண்டறியவும்', 'Who uses CurriculumBridge?': 'CurriculumBridge யாருக்குப் பயன்படும்?', 'Students': 'மாணவர்கள்', 'Teachers': 'ஆசிரியர்கள்', 'Coordinators': 'ஒருங்கிணைப்பாளர்கள்', 'Textbooks': 'பாடப்புத்தகங்கள்', 'Syllabuses': 'பாடத்திட்டங்கள்', 'Question papers': 'வினாத்தாள்கள்', 'Study materials': 'கற்றல் பொருட்கள்', 'Frequently asked questions': 'அடிக்கடி கேட்கப்படும் கேள்விகள்'})

# Homepage copy pending native review.
TAMIL.update({
    'Welcome page sections': 'முகப்புப் பக்கப் பிரிவுகள்',
    'Suggestions include search examples. Only reviewed resources are available to learners.': 'தேடலுக்கான எடுத்துக்காட்டுகளும் காட்டப்படுகின்றன. மதிப்பாய்வு செய்த வளங்கள் மட்டுமே மாணவர்களுக்குக் கிடைக்கும்.',
    'Why it matters': 'இது ஏன் முக்கியம்?',
    'How it works': 'எப்படிச் செயல்படுகிறது?',
    'Try an example': 'முயன்று பாருங்கள்',
    'Resources': 'கற்றல் வளங்கள்',
    'FAQs': 'கேள்விகள்',
    'Changing schools, boards or languages can feel like starting a new chapter. Find your next learning step with your teacher.': 'பள்ளி, கல்வி வாரியம் அல்லது மொழி மாறும்போது எல்லாமே புதிதாகத் தோன்றலாம். அடுத்து என்ன கற்கலாம் என்பதை ஆசிரியருடன் சேர்ந்து கண்டறியுங்கள்.',
    'Try a learning activity →': 'ஒரு பயிற்சியை முயலுங்கள் →',
    'The challenge': 'சவால்',
    'A new class may study a topic earlier or later. A learner may also use a different language in class. Missing records do not tell us what someone knows.': 'புதிய வகுப்பில் ஒரு பாடத்தை முன்னதாகவோ பின்னரோ கற்பிக்கலாம். பயிற்றுமொழியும் மாறலாம். பதிவுகள் இல்லாததால் ஒருவருக்கு என்ன தெரியும் என்று முடிவு செய்ய முடியாது.',
    "A short check and a teacher's review help identify what to practise and what still needs checking.": 'ஒரு சிறு சோதனையும் ஆசிரியரின் மதிப்பாய்வும் எதைப் பயிற்சி செய்ய வேண்டும், எதை இன்னும் சோதிக்க வேண்டும் என்பதை அறிய உதவும்.',
    'The learning journey': 'கற்றல் பயணம்',
    'Look at the recorded topics in the old and new curricula. Uncertain matches stay under review.': 'பழைய மற்றும் புதிய பாடத்திட்டங்களில் பதிவான தலைப்புகளை ஒப்பிடுங்கள். உறுதியற்ற பொருத்தங்கள் மதிப்பாய்வுக்குக் காத்திருக்கும்.',
    'Try a short diagnostic. Answers provide evidence about individual concepts.': 'சிறு சோதனையை முயலுங்கள். பதில்கள் ஒவ்வொரு கருத்தையும் எந்த அளவு புரிந்துள்ளீர்கள் என்பதைக் காட்டும்.',
    'See suggested steps and their prerequisites. A teacher reviews the plan before assigning it.': 'பரிந்துரைக்கப்பட்ட படிகளையும் அவற்றுக்கு முன் கற்க வேண்டியவற்றையும் பாருங்கள். திட்டத்தை ஒதுக்கும் முன் ஆசிரியர் மதிப்பாய்வு செய்வார்.',
    'Follow approved steps, practise and check progress again.': 'அங்கீகரித்த படிகளைப் பின்பற்றிப் பயிற்சி செய்யுங்கள். முன்னேற்றத்தை மீண்டும் சரிபாருங்கள்.',
    'Fictional example': 'கற்பனை எடுத்துக்காட்டு',
    'A learner moves to a class studying fractions. We can check one idea together: which fraction is equal to one half?': 'ஒரு மாணவர் பின்னங்களைக் கற்கும் வகுப்புக்கு மாறுகிறார். அரைக்குச் சமமான பின்னம் எது என்று பார்ப்போமா?',
    'Check your answer →': 'விடையைச் சரிபாருங்கள் →',
    'No account needed. This example does not create a learner record.': 'கணக்கு தேவையில்லை. இந்தப் பயிற்சி மாணவர் பதிவை உருவாக்காது.',
    'Resource library': 'கற்றல் வள நூலகம்',
    'Explore approved resources by board, class, subject, language and year. For example, a teacher can look for Class 7 Mathematics in English or Hindi when planning a transfer.': 'வாரியம், வகுப்பு, பாடம், மொழி, ஆண்டு ஆகியவற்றின் அடிப்படையில் அங்கீகரித்த வளங்களைத் தேடலாம். எடுத்துக்காட்டாக ஏழாம் வகுப்புக் கணிதத்தை ஆங்கிலம் அல்லது இந்தியில் தேடலாம்.',
    'Book catalogue references for a particular class and edition.': 'வகுப்பு மற்றும் பதிப்புக்கான நூல் பட்டியல் குறிப்புகள்.',
    'Curriculum scope and source information for comparing topics.': 'தலைப்புகளை ஒப்பிடப் பாடத்திட்ட வரம்பும் ஆதார விவரங்களும்.',
    'Reviewed assessment references for understanding question formats.': 'கேள்வி வடிவங்களை அறிய மதிப்பாய்வு செய்த மதிப்பீட்டுக் குறிப்புகள்.',
    'Supplementary resources to support teacher-guided practice.': 'ஆசிரியர் வழிகாட்டும் பயிற்சிக்கான துணை வளங்கள்.',
    'Broader collections may be under review. A catalogue entry does not grant access to a file or permission to copy it.': 'சில தொகுப்புகள் மதிப்பாய்வில் இருக்கலாம். பட்டியலில் ஒரு கோப்பு இருப்பதால் அதைத் திறக்கவோ நகலெடுக்கவோ அனுமதி கிடைக்காது.',
    'Regional-language coverage is a goal. Available languages vary by source. Only approved resources are shown to learners, and linked files retain their own access permissions.': 'மாநில மொழிகளில் வளங்களை வழங்குவது எங்கள் இலக்கு. கிடைக்கும் மொழிகள் ஆதாரத்தைப் பொறுத்தது. அங்கீகரித்த வளங்கள் மட்டுமே மாணவர்களுக்குத் தெரியும். கோப்புகளுக்கான அணுகல் விதிகள் தொடரும்.',
    'Sign in to explore approved resources →': 'அங்கீகரித்த வளங்களைக் காண உள்நுழையுங்கள் →',
    'Complete short checks and follow teacher-approved learning steps.': 'சிறு சோதனைகளை முடித்து ஆசிரியர் அங்கீகரித்த படிகளைப் பின்பற்றுங்கள்.',
    "Review evidence, adjust plans and track assigned learners' progress.": 'பதில்களை மதிப்பாய்வு செய்து திட்டங்களை மாற்றுங்கள். உங்களுக்கு ஒதுக்கிய மாணவர்களின் முன்னேற்றத்தைக் கண்காணியுங்கள்.',
    'Review curriculum sources and mappings, and inspect the audit history.': 'பாடத்திட்ட ஆதாரங்களையும் பொருத்தங்களையும் மதிப்பாய்வு செய்து தணிக்கைப் பதிவுகளைப் பாருங்கள்.',
    'India and beyond': 'இந்தியாவும் பிற நாடுகளும்',
    'Built for different learning journeys': 'பலவிதமான கற்றல் பயணங்களுக்கு',
    'Our goal is to support moves across Indian states, boards and languages, and eventually more international programmes. Catalogue entries and translations have different levels of review. Coverage is partial.': 'இந்திய மாநிலங்கள், கல்வி வாரியங்கள் மற்றும் மொழிகளுக்கு இடையே மாறும் மாணவர்களுக்கு உதவுவதே இலக்கு. பிற நாட்டுப் பாடத்திட்டங்களுக்கும் விரிவுபடுத்த விரும்புகிறோம். பட்டியலும் மொழிபெயர்ப்புகளும் பல்வேறு மதிப்பாய்வு நிலைகளில் உள்ளன. தகவல்கள் இன்னும் முழுமையடையவில்லை.',
    'We use synthetic examples for demonstrations. Private learner records and unapproved resources stay behind access controls.': 'விளக்கங்களுக்குக் கற்பனை எடுத்துக்காட்டுகளைப் பயன்படுத்துகிறோம். தனிப்பட்ட மாணவர் பதிவுகளையும் அங்கீகரிக்காத வளங்களையும் அனுமதி உள்ளவர்கள் மட்டுமே பார்க்கலாம்.',
    'Does changing boards mean a learner has a gap?': 'வாரியம் மாறினால் கற்றலில் இடைவெளி இருக்குமா?',
    'No. A curriculum difference suggests something to check. Diagnostic evidence and teacher review guide the plan.': 'அப்படிக் கூற முடியாது. பாடத்திட்ட வேறுபாடு எதைச் சோதிக்கலாம் என்று காட்டும். சோதனை முடிவுகளும் ஆசிரியரின் மதிப்பாய்வும் திட்டத்திற்கு வழிகாட்டும்.',
    'Can I try it without an account?': 'கணக்கு இல்லாமல் முயலலாமா?',
    'Yes. The fictional activity works without registration and does not save your answer as learner evidence.': 'ஆம். பதிவு இல்லாமலே முயலலாம். உங்கள் பதில் மாணவர் மதிப்பீடாகச் சேமிக்கப்படாது.',
    'Who can approve a plan?': 'திட்டத்தை யார் அங்கீகரிக்கலாம்?',
    'An authorized teacher reviews the plan before it becomes visible to the assigned learner.': 'அனுமதி பெற்ற ஆசிரியர் மதிப்பாய்வு செய்து அங்கீகரித்த பிறகே மாணவருக்குத் திட்டம் தெரியும்.',
    'Can I register as a teacher?': 'ஆசிரியராகப் பதிவு செய்யலாமா?',
    'Public registration creates an unassigned learner account only. Teacher and coordinator access must be provisioned by an authorized administrator.': 'பொதுப் பதிவில் கற்றவர் கணக்கு மட்டுமே உருவாகும். மாணவர் பதிவு தனியாக இணைக்கப்படும். ஆசிரியர் மற்றும் ஒருங்கிணைப்பாளர் அணுகலை அங்கீகரிக்கப்பட்ட நிர்வாகி வழங்க வேண்டும்.',
    'Ready to take the next step?': 'அடுத்த படிக்குத் தயாரா?',
    'Try the activity': 'பயிற்சியை முயலுங்கள்',
    'Back to top': 'மேலே செல்லவும்',
})

TAMIL.update({
    'Content language': 'உள்ளடக்க மொழி',
    'Teaching medium': 'பயிற்றுமொழி',
    'Country / state': 'நாடு / மாநிலம்',
    'Edition / year': 'பதிப்பு / ஆண்டு',
    'Programme': 'கல்வித் திட்டம்',
    'Term': 'பருவம்',
    'Publisher': 'பதிப்பாளர்',
    'Not recorded': 'பதிவு செய்யப்படவில்லை',
    'Page': 'பக்கம்',
    'Previous': 'முந்தைய பக்கம்',
    'Next': 'அடுத்த பக்கம்',
    'Resource pages': 'வளப் பக்கங்கள்',
    'Only approved Google Drive links': 'அங்கீகரிக்கப்பட்ட Google Drive இணைப்புகள் மட்டும்',
    'Use the Google account with access to the file.': 'கோப்பைத் திறக்க அனுமதி உள்ள Google கணக்கைப் பயன்படுத்துங்கள்.',
    'Open in Drive with your existing access': 'உங்கள் அனுமதியுடன் Drive இல் திறக்கவும்',
    'Drive metadata only · existing viewer permissions apply.': 'Drive கோப்பு விவரங்கள் மட்டும். கோப்பைப் பார்க்க ஏற்கெனவே அனுமதி தேவை.',
    'Catalogue metadata only · file access and reuse permission require separate review.': 'பட்டியல் விவரங்கள் மட்டும். கோப்பைத் திறக்கவும் மீண்டும் பயன்படுத்தவும் தனி மதிப்பாய்வு தேவை.',
    'Reviewed resource descriptions and approved links. Coverage is partial. File access depends on rights and permission.': 'மதிப்பாய்வு செய்த வள விவரங்களும் அங்கீகரித்த இணைப்புகளும் இங்கே உள்ளன. பட்டியல் முழுமையடையவில்லை. கோப்புகளைத் திறக்க அனுமதி தேவை.',
    'Open private resource': 'தனிப்பட்ட வளத்தைத் திறக்கவும்',
    'New here?': 'புதியவரா?',
    'Account created': 'கணக்கு உருவாக்கப்பட்டது',
    'Sign in with your nickname and password. Your teacher can help assign your learning record.': 'உங்கள் புனைப்பெயர் மற்றும் கடவுச்சொல்லுடன் உள்நுழையுங்கள். கற்றல் பதிவை இணைக்க ஆசிரியர் உதவுவார்.',
    'Could not create the account. Check your username and password requirements.': 'கணக்கை உருவாக்க முடியவில்லை. பயனர்பெயரையும் கடவுச்சொல் விதிகளையும் சரிபாருங்கள்.',
    'Could not create the account. Try another username.': 'கணக்கை உருவாக்க முடியவில்லை. வேறொரு பயனர்பெயரை முயலுங்கள்.',
    'Too many attempts. Please try again in a few minutes.': 'பல முயற்சிகள் செய்துள்ளீர்கள். சில நிமிடங்களில் மீண்டும் முயலுங்கள்.',
})
