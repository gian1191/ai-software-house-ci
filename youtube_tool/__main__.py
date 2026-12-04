"""CLI per youtube_tool: search, info, transcript, describe."""
import sys
import argparse
from typing import List, Optional

from youtube_tool import search, video_info, get_transcript, describe_video


def create_parser() -> argparse.ArgumentParser:
    """Crea il parser degli argomenti CLI."""
    parser = argparse.ArgumentParser(
        prog='python -m youtube_tool',
        description='Strumenti per YouTube: ricerca, info, trascrizione, descrizione video.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Esempi:
  python -m youtube_tool search "python tutorial" --max 5
  python -m youtube_tool info https://www.youtube.com/watch?v=VIDEO_ID
  python -m youtube_tool transcript https://www.youtube.com/watch?v=VIDEO_ID --lang it en
  python -m youtube_tool describe https://www.youtube.com/watch?v=VIDEO_ID "Di cosa parla il video?"
        """
    )
    subparsers = parser.add_subparsers(dest='command', help='Comandi disponibili')
    
    # search
    search_parser = subparsers.add_parser('search', help='Cerca video su YouTube')
    search_parser.add_argument('query', type=str, help='Query di ricerca')
    search_parser.add_argument('--max', '-n', type=int, default=10, help='Max risultati (default: 10)')
    
    # info
    info_parser = subparsers.add_parser('info', help='Info dettagliate di un video')
    info_parser.add_argument('url', type=str, help='URL del video YouTube')
    
    # transcript
    transcript_parser = subparsers.add_parser('transcript', help='Estrae la trascrizione di un video')
    transcript_parser.add_argument('url', type=str, help='URL del video YouTube')
    transcript_parser.add_argument('--lang', '-l', nargs='+', default=['it', 'en'], help='Lingue in ordine di preferenza (default: it en)')
    
    # describe
    describe_parser = subparsers.add_parser('describe', help='Descrive un video rispondendo a una domanda')
    describe_parser.add_argument('url', type=str, help='URL del video YouTube')
    describe_parser.add_argument('domanda', type=str, help='Domanda da porre sul video')
    
    return parser


def cmd_search(args) -> int:
    """Esegue ricerca video."""
    try:
        results = search(args.query, n=args.max)
        if not results:
            print("Nessun risultato trovato.")
            return 0
        for i, video in enumerate(results, 1):
            print(f"{i}. {video['title']}")
            print(f"   ID: {video['id']}")
            print(f"   Canale: {video['channel']}")
            print(f"   Durata: {video['duration']}s" if video['duration'] else "   Durata: N/A")
            print(f"   Visualizzazioni: {video['view_count']:,}" if video['view_count'] else "   Visualizzazioni: N/A")
            print(f"   URL: {video['url']}")
            print()
        return 0
    except Exception as e:
        print(f"Errore: {e}", file=sys.stderr)
        return 1


def cmd_info(args) -> int:
    """Mostra info dettagliate video."""
    try:
        info = video_info(args.url)
        print(f"Titolo: {info['title']}")
        print(f"ID: {info['id']}")
        print(f"Canale: {info['channel']}")
        print(f"Durata: {info['duration']}s" if info['duration'] else "Durata: N/A")
        print(f"Data upload: {info['upload_date']}" if info['upload_date'] else "Data upload: N/A")
        print(f"Visualizzazioni: {info['view_count']:,}" if info['view_count'] else "Visualizzazioni: N/A")
        print(f"Descrizione: {info['description'][:500]}..." if info['description'] and len(info['description']) > 500 else f"Descrizione: {info['description'] or 'N/A'}")
        print(f"\nVideo correlati ({len(info['related_videos'])}):")
        for i, rel in enumerate(info['related_videos'][:5], 1):
            print(f"  {i}. {rel['title']} ({rel['channel']})")
        if len(info['related_videos']) > 5:
            print(f"  ... e altri {len(info['related_videos']) - 5}")
        return 0
    except Exception as e:
        print(f"Errore: {e}", file=sys.stderr)
        return 1


def cmd_transcript(args) -> int:
    """Estrae e stampa la trascrizione."""
    try:
        transcript = get_transcript(args.url, lingue=args.lang)
        print(transcript)
        return 0
    except Exception as e:
        print(f"Errore: {e}", file=sys.stderr)
        return 1


def cmd_describe(args) -> int:
    """Descrive il video rispondendo alla domanda."""
    try:
        response = describe_video(args.url, args.domanda)
        print(response)
        return 0
    except Exception as e:
        print(f"Errore: {e}", file=sys.stderr)
        return 1


def main() -> int:
    """Entry point CLI."""
    parser = create_parser()
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    commands = {
        'search': cmd_search,
        'info': cmd_info,
        'transcript': cmd_transcript,
        'describe': cmd_describe,
    }
    
    return commands[args.command](args)


if __name__ == '__main__':
    sys.exit(main())

